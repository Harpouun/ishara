import { CAMERA } from "@/lib/settings";
import type { CameraFailure } from "@/lib/i18n/messages";

export type CameraResult =
  | { ok: true; stream: MediaStream; fps: number | null }
  | { ok: false; failure: CameraFailure; fps?: number };

export const meetsMinimum = (fps: number) => fps >= CAMERA.minFps;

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

// Only `ideal` values: each phone picks the closest mode it really has instead of failing outright.
async function open(size: { width: number; height: number }) {
  const stream = await navigator.mediaDevices.getUserMedia({
    audio: false,
    video: {
      facingMode: "user",
      width: { ideal: size.width },
      height: { ideal: size.height },
      frameRate: { ideal: CAMERA.targetFps },
    },
  });
  await tuneForMotion(stream.getVideoTracks()[0]);
  return stream;
}

/**
 * Per-device tuning from what the camera says it supports: keep exposure and focus automatic and
 * continuous (hands move fast), and ask for the highest frame rate up to the target the device offers.
 * Every setting is optional; a device that refuses one keeps its defaults.
 */
async function tuneForMotion(track: MediaStreamTrack | undefined) {
  if (!track || typeof track.getCapabilities !== "function") return;
  const caps = track.getCapabilities() as MediaTrackCapabilities & { exposureMode?: string[]; focusMode?: string[] };
  const advanced: Record<string, unknown>[] = [];
  if (caps.exposureMode?.includes("continuous")) advanced.push({ exposureMode: "continuous" });
  if (caps.focusMode?.includes("continuous")) advanced.push({ focusMode: "continuous" });
  const maxFps = caps.frameRate?.max;
  const constraints: MediaTrackConstraints = { advanced: advanced as MediaTrackConstraintSet[] };
  if (maxFps) constraints.frameRate = { ideal: Math.min(maxFps, CAMERA.targetFps) };
  await track.applyConstraints(constraints).catch(() => undefined);
}

/**
 * Counts frames actually painted into the preview, after a warm-up, because some devices report 30 fps
 * and deliver less, and every camera is slow for its first half second.
 */
export function measureFps(video: HTMLVideoElement): Promise<number | null> {
  if (typeof video.requestVideoFrameCallback !== "function") {
    const reported = video.srcObject instanceof MediaStream ? video.srcObject.getVideoTracks()[0]?.getSettings().frameRate : undefined;
    return Promise.resolve(reported ?? null);
  }
  return new Promise((resolve) => {
    let start: number | null = null;
    let frames = 0;
    let done = false;
    const finish = (value: number) => {
      if (done) return;
      done = true;
      resolve(value);
    };
    // Presentation time, not mediaTime: a live camera stream does not always advance mediaTime.
    const onFrame = (now: DOMHighResTimeStamp) => {
      if (done) return;
      if (start === null) start = now + CAMERA.warmupMs;
      if (now >= start) frames += 1;
      const elapsed = now - start;
      if (elapsed >= CAMERA.measureMs) finish(frames / (elapsed / 1000));
      else video.requestVideoFrameCallback(onFrame);
    };
    video.requestVideoFrameCallback(onFrame);
    // A frozen camera never calls back; treat it as zero rather than hanging.
    setTimeout(() => finish(frames / (CAMERA.measureMs / 1000)), (CAMERA.warmupMs + CAMERA.measureMs) * 3);
  });
}

/**
 * Opens the front camera: tries 720p, 480p, then 360p (a lower resolution often unlocks a higher frame
 * rate), keeps whichever delivers more frames, and refuses only when even the best is a frozen camera.
 * Each attempt is released before the next, because many phones cannot open the same camera twice.
 */
export async function startCamera(attach: (stream: MediaStream) => Promise<HTMLVideoElement>): Promise<CameraResult> {
  if (!window.isSecureContext) return { ok: false, failure: "insecure" };
  if (!navigator.mediaDevices?.getUserMedia) return { ok: false, failure: "unknown" };

  const sizes = [CAMERA.ideal, CAMERA.fallback, CAMERA.lowest];
  let best: { size: (typeof sizes)[number]; fps: number } | null = null;
  for (const size of sizes) {
    let stream: MediaStream;
    try {
      stream = await open(size);
    } catch (error) {
      if (best) break;
      return { ok: false, failure: failureFor(error) };
    }
    const fps = await measureFps(await attach(stream));
    // Good enough: stop searching, every extra attempt costs the person a second of black screen.
    if (fps === null || fps >= CAMERA.targetFps * 0.8) return { ok: true, stream, fps };
    // A smaller size that brought no real gain means the limit is the light, not the resolution: stop here.
    const noGain = best !== null && fps < best.fps + 2;
    if (!best || fps > best.fps) best = { size, fps };
    const isLast = size === sizes[sizes.length - 1] || noGain;
    if (isLast && best.size === size && meetsMinimum(fps)) return { ok: true, stream, fps };
    stopStream(stream);
    if (isLast) break;
  }

  if (!best || !meetsMinimum(best.fps)) return { ok: false, failure: "too_slow", fps: best?.fps ?? 0 };
  try {
    const stream = await open(best.size);
    await attach(stream);
    return { ok: true, stream, fps: best.fps };
  } catch (error) {
    return { ok: false, failure: failureFor(error) };
  }
}
