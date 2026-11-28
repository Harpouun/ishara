import { AUDIO } from "@/lib/settings";
import type { MicFailure } from "@/lib/i18n/messages";

export interface Recording {
  /** Stops capture, releases the microphone and returns the audio in a format the contract accepts. */
  stop(): Promise<Blob>;
  cancel(): void;
}

export class RecorderError extends Error {
  constructor(readonly failure: MicFailure) {
    super(failure);
    this.name = "RecorderError";
  }
}

// The contract accepts webm, ogg and wav. Safari's MediaRecorder only makes mp4, so it takes the WAV path.
const RECORDER_TYPES = ["audio/webm;codecs=opus", "audio/webm", "audio/ogg;codecs=opus", "audio/ogg"];

function micFailure(error: unknown): MicFailure {
  const name = error instanceof DOMException ? error.name : "";
  if (name === "NotAllowedError" || name === "SecurityError") return "permission";
  if (name === "NotFoundError") return "no_mic";
  return "unknown";
}

function checkSize(blob: Blob): Blob {
  if (blob.size > AUDIO.maxBytes) throw new RecorderError("too_large");
  return blob;
}

export async function startRecording(onLimit: () => void): Promise<Recording> {
  if (!navigator.mediaDevices?.getUserMedia) throw new RecorderError("unsupported");
  let stream: MediaStream;
  try {
    stream = await navigator.mediaDevices.getUserMedia({
      audio: { echoCancellation: true, noiseSuppression: true, channelCount: 1 },
      video: false,
    });
  } catch (error) {
    throw new RecorderError(micFailure(error));
  }
  const release = () => stream.getTracks().forEach((t) => t.stop());
  const limit = setTimeout(onLimit, AUDIO.maxDurationMs);

  const type = typeof MediaRecorder === "undefined" ? undefined : RECORDER_TYPES.find((t) => MediaRecorder.isTypeSupported(t));
  try {
    const recording = type ? mediaRecorder(stream, type) : await wavRecorder(stream);
    return {
      async stop() {
        clearTimeout(limit);
        try {
          return checkSize(await recording.stop());
        } finally {
          release();
        }
      },
      cancel() {
        clearTimeout(limit);
        recording.cancel();
        release();
      },
    };
  } catch (error) {
    clearTimeout(limit);
    release();
    throw error instanceof RecorderError ? error : new RecorderError("unsupported");
  }
}

function mediaRecorder(stream: MediaStream, type: string): Recording {
  const recorder = new MediaRecorder(stream, { mimeType: type });
  const chunks: Blob[] = [];
  recorder.ondataavailable = (e) => e.data.size > 0 && chunks.push(e.data);
  recorder.start();
  return {
    stop: () =>
      new Promise((resolve, reject) => {
        recorder.onstop = () => resolve(new Blob(chunks, { type: type.split(";")[0] }));
        recorder.onerror = () => reject(new RecorderError("unknown"));
        recorder.stop();
      }),
    cancel: () => recorder.state !== "inactive" && recorder.stop(),
  };
}

async function wavRecorder(stream: MediaStream): Promise<Recording> {
  const context = new AudioContext();
  await context.audioWorklet.addModule("/pcm-recorder.worklet.js");
  const source = context.createMediaStreamSource(stream);
  const node = new AudioWorkletNode(context, "pcm-recorder");
  const chunks: Float32Array[] = [];
  node.port.onmessage = (e: MessageEvent<Float32Array>) => chunks.push(e.data);
  source.connect(node);
  const finish = async () => {
    source.disconnect();
    node.disconnect();
    await context.close();
  };
  return {
    async stop() {
      const rate = context.sampleRate;
      await finish();
      return encodeWav(downsample(concat(chunks), rate, AUDIO.wavSampleRate), AUDIO.wavSampleRate);
    },
    cancel() {
      void finish();
    },
  };
}

function concat(chunks: Float32Array[]): Float32Array {
  const out = new Float32Array(chunks.reduce((n, c) => n + c.length, 0));
  let offset = 0;
  for (const c of chunks) {
    out.set(c, offset);
    offset += c.length;
  }
  return out;
}

/** Box-filter downsampling: speech recognition needs 16 kHz, and averaging avoids the worst aliasing. */
function downsample(input: Float32Array, from: number, to: number): Float32Array {
  if (from <= to) return input;
  const ratio = from / to;
  const out = new Float32Array(Math.floor(input.length / ratio));
  for (let i = 0; i < out.length; i++) {
    const start = Math.floor(i * ratio);
    const end = Math.min(input.length, Math.floor((i + 1) * ratio));
    let sum = 0;
    for (let j = start; j < end; j++) sum += input[j];
    out[i] = sum / Math.max(1, end - start);
  }
  return out;
}

function encodeWav(samples: Float32Array, rate: number): Blob {
  const view = new DataView(new ArrayBuffer(44 + samples.length * 2));
  const text = (offset: number, s: string) => [...s].forEach((ch, i) => view.setUint8(offset + i, ch.charCodeAt(0)));
  text(0, "RIFF");
  view.setUint32(4, 36 + samples.length * 2, true);
  text(8, "WAVE");
  text(12, "fmt ");
  view.setUint32(16, 16, true);
  view.setUint16(20, 1, true);
  view.setUint16(22, 1, true);
  view.setUint32(24, rate, true);
  view.setUint32(28, rate * 2, true);
  view.setUint16(32, 2, true);
  view.setUint16(34, 16, true);
  text(36, "data");
  view.setUint32(40, samples.length * 2, true);
  samples.forEach((s, i) => {
    const v = Math.max(-1, Math.min(1, s));
    view.setInt16(44 + i * 2, v < 0 ? v * 0x8000 : v * 0x7fff, true);
  });
  return new Blob([view], { type: "audio/wav" });
}
