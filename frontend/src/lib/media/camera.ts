import { CAMERA } from "@/lib/settings";
import type { CameraFailure } from "@/lib/i18n/messages";

export type CameraResult =
  | { ok: true; stream: MediaStream; fps: number | null }
  | { ok: false; failure: CameraFailure; fps?: number };

/** Frame-rate measurement jitters a little around the true rate; 29.6 measured from a 30 fps camera is a pass. */
const MEASUREMENT_TOLERANCE = 0.95;
const MEASURE_MS = 1_000;

export const meetsTarget = (fps: number) => fps >= CAMERA.targetFps * MEASUREMENT_TOLERANCE;

function failureFor(error: unknown): CameraFailure {
  const name = error instanceof DOMException ? error.name : "";
  if (name === "NotAllowedError" || name === "SecurityError") return "permission";
  if (name === "NotFoundError") return "no_camera";
  if (name === "NotReadableError" || name === "AbortError") return "busy";
  if (name === "OverconstrainedError") return "too_slow";
  return "unknown";
}

export function stopStream(stream: MediaStream | null | undefined) {
  stream?.getTracks().forEach((track) => track.stop());
}

// Never `min` in the constraints: it makes getUserMedia throw on weak phones instead of letting us explain.
function open(size: { width: number; height: number }) {
  return navigator.mediaDevices.getUserMedia({
    audio: false,
    video: {
      facingMode: "user",
      width: { ideal: size.width },
      height: { ideal: size.height },
      frameRate: { ideal: CAMERA.targetFps },
    },
  });
}

/** Counts frames actually painted into the preview, because some devices report 30 fps and deliver less. */
export function measureFps(video: HTMLVideoElement): Promise<number | null> {
  if (typeof video.requestVideoFrameCallback !== "function") {
    const reported = video.srcObject instanceof MediaStream ? video.srcObject.getVideoTracks()[0]?.getSettings().frameRate : undefined;
    return Promise.resolve(reported ?? null);
  }
  return new Promise((resolve) => {
    let first: number | null = null;
    let frames = 0;
    // Presentation time, not mediaTime: a live camera stream does not always advance mediaTime.
    const onFrame = (now: DOMHighResTimeStamp) => {
      if (first === null) first = now;
      else frames += 1;
      const elapsedMs = now - first;
      if (elapsedMs >= MEASURE_MS) resolve(frames / (elapsedMs / 1000));
      else video.requestVideoFrameCallback(onFrame);
    };
    video.requestVideoFrameCallback(onFrame);
    // A frozen camera never calls back; treat it as zero rather than hanging the start screen.
    setTimeout(() => resolve(frames > 0 && first !== null ? frames / (MEASURE_MS / 1000) : 0), MEASURE_MS * 3);
  });
}

/**
 * Opens the front camera following the team rule: ask for ideal 30 fps at 720p, measure what arrives,
 * retry at 640x480 (lower resolution often unlocks 30 fps), and report `too_slow` only after both.
 */
export async function startCamera(attach: (stream: MediaStream) => Promise<HTMLVideoElement>): Promise<CameraResult> {
  if (!window.isSecureContext) return { ok: false, failure: "insecure" };
  if (!navigator.mediaDevices?.getUserMedia) return { ok: false, failure: "unknown" };

  let fps: number | null = null;
  for (const size of [CAMERA.ideal, CAMERA.fallback]) {
    let stream: MediaStream;
    try {
      stream = await open(size);
    } catch (error) {
      return { ok: false, failure: failureFor(error) };
    }
    fps = await measureFps(await attach(stream));
    if (fps === null || meetsTarget(fps)) return { ok: true, stream, fps };
    stopStream(stream);
  }
  return { ok: false, failure: "too_slow", fps: fps ?? 0 };
}
