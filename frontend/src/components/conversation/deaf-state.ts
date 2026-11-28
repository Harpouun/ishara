import { CAMERA } from "@/lib/settings";
import type { QualityReason, Recognition, WorkerMessage } from "@/lib/api/types";
import type { CameraFailure } from "@/lib/i18n/messages";

type WorkerErrorCode = Extract<WorkerMessage, { type: "error" }>["data"]["code"];

/*
  Turn-based recording. The deaf person presses Record, signs, presses Stop, then confirms the
  recognised signs. Recognition results only count while recording is on, so hands moving at any other
  time (tapping the screen, pointing, talking) are never read as a message.
*/

export type DeafPhase =
  | { kind: "camera" }
  | { kind: "camera_failed"; failure: CameraFailure; fps?: number }
  /** `workerReady`: the worker can join and say so before the camera track has finished publishing. */
  | { kind: "connecting"; workerReady: boolean }
  | { kind: "connect_failed" }
  | { kind: "waiting_worker" }
  | { kind: "ready" }
  | { kind: "recording"; startedAt: number; segments: Recognition[]; partial: Recognition | null; signingNow: boolean }
  /** Stop was pressed while a sign was still open: waiting for the worker's final result for it. */
  | { kind: "reading"; segments: Recognition[] }
  | { kind: "review"; recognition: Recognition; picks: Record<number, string>; sendFailed: boolean }
  | { kind: "sending"; recognition: Recognition; picks: Record<number, string> }
  /** `after` is where the screen returns once the confirmation has been seen. */
  | { kind: "sent"; text: string; after: DeafPhase }
  | { kind: "nothing" }
  | { kind: "worker_error"; code: WorkerErrorCode }
  | { kind: "model_unavailable" }
  | { kind: "lost" };

export interface DeafState {
  phase: DeafPhase;
  quality: { reason: QualityReason; fps?: number } | null;
}

export type DeafEvent =
  | { type: "camera_failed"; failure: CameraFailure; fps?: number }
  | { type: "camera_retry" }
  | { type: "camera_ok"; fps?: number | null }
  | { type: "connected" }
  | { type: "connect_failed" }
  | { type: "worker"; message: WorkerMessage }
  | { type: "record_start"; at: number }
  | { type: "record_stop" }
  | { type: "read_timeout" }
  | { type: "pick"; index: number; glossId: string }
  | { type: "send" }
  | { type: "send_failed" }
  | { type: "sent"; text: string }
  | { type: "redo" }
  | { type: "sent_shown" }
  | { type: "lost" };

export const initialDeafState: DeafState = { phase: { kind: "camera" }, quality: null };

/** Phases from which a new recording can start. */
export const CAN_RECORD = new Set<DeafPhase["kind"]>(["ready", "nothing", "worker_error", "sent"]);

/** Phases a sent message must not paper over: the camera, model or connection is still unusable after it. */
const BLOCKED = new Set<DeafPhase["kind"]>(["camera_failed", "connect_failed", "model_unavailable", "lost"]);

export function deafReducer(state: DeafState, event: DeafEvent): DeafState {
  const { phase } = state;
  switch (event.type) {
    case "camera_failed":
      return { ...state, phase: { kind: "camera_failed", failure: event.failure, fps: event.fps } };
    case "camera_retry":
      return { ...state, phase: { kind: "camera" } };
    case "camera_ok":
      // A slow camera still works; it only earns a hint (more light), never a block.
      return {
        quality: event.fps != null && event.fps < CAMERA.goodFps ? { reason: "low_fps", fps: event.fps } : state.quality,
        phase: { kind: "connecting", workerReady: false },
      };
    case "connected":
      if (phase.kind !== "connecting") return state;
      return { ...state, phase: phase.workerReady ? { kind: "ready" } : { kind: "waiting_worker" } };
    case "connect_failed":
      return { ...state, phase: { kind: "connect_failed" } };
    case "lost":
      return { ...state, phase: { kind: "lost" } };
    case "worker":
      return onWorker(state, event.message);
    case "record_start":
      if (!CAN_RECORD.has(phase.kind)) return state;
      return { quality: null, phase: { kind: "recording", startedAt: event.at, segments: [], partial: null, signingNow: false } };
    case "record_stop":
      if (phase.kind !== "recording") return state;
      // A sign still in progress gets its final result first; otherwise the message is complete now.
      return phase.signingNow || phase.partial ? { ...state, phase: { kind: "reading", segments: phase.segments } } : finish(state, phase.segments);
    case "read_timeout":
      return phase.kind === "reading" ? finish(state, phase.segments) : state;
    case "pick":
      if (phase.kind !== "review") return state;
      return { ...state, phase: { ...phase, picks: { ...phase.picks, [event.index]: event.glossId }, sendFailed: false } };
    case "send":
      if (phase.kind !== "review") return state;
      return { ...state, phase: { kind: "sending", recognition: phase.recognition, picks: phase.picks } };
    case "send_failed":
      if (phase.kind !== "sending") return state;
      return { ...state, phase: { kind: "review", recognition: phase.recognition, picks: phase.picks, sendFailed: true } };
    case "sent":
      return { ...state, phase: { kind: "sent", text: event.text, after: returnPhase(phase) } };
    case "sent_shown":
      return phase.kind === "sent" ? { ...state, phase: phase.after } : state;
    case "redo":
      return { ...state, phase: { kind: "ready" } };
  }
}

function returnPhase(phase: DeafPhase): DeafPhase {
  if (phase.kind === "sent") return phase.after;
  return BLOCKED.has(phase.kind) ? phase : { kind: "ready" };
}

function finish(state: DeafState, segments: Recognition[]): DeafState {
  const merged = mergeSegments(segments);
  return merged
    ? { ...state, phase: { kind: "review", recognition: merged, picks: {}, sendFailed: false } }
    : { ...state, phase: { kind: "nothing" } };
}

function onWorker(state: DeafState, message: WorkerMessage): DeafState {
  const { phase } = state;
  switch (message.type) {
    case "worker.ready":
      if (phase.kind === "connecting") return { ...state, phase: { ...phase, workerReady: true } };
      return phase.kind === "waiting_worker" ? { ...state, phase: { kind: "ready" } } : state;
    case "signing.started":
      return phase.kind === "recording" ? { ...state, phase: { ...phase, signingNow: true } } : state;
    case "recognition.partial":
      return phase.kind === "recording" ? { ...state, phase: { ...phase, partial: message.data } } : state;
    case "signing.ended":
      return phase.kind === "recording" ? { ...state, phase: { ...phase, signingNow: false } } : state;
    case "recognition.final":
      if (phase.kind === "recording") {
        return { ...state, phase: { ...phase, segments: [...phase.segments, message.data], partial: null, signingNow: false } };
      }
      if (phase.kind === "reading") return finish(state, [...phase.segments, message.data]);
      return state;
    case "quality.warning":
      return { ...state, quality: { reason: message.data.reason, fps: message.data.measured_fps } };
    case "error":
      if (message.data.code === "MODEL_LOAD_FAILED") return { ...state, phase: { kind: "model_unavailable" } };
      if (phase.kind === "recording" || phase.kind === "reading") return { ...state, phase: { kind: "worker_error", code: message.data.code } };
      return state;
  }
}

/** One message from every segment signed during a recording, in order, with continuous sign indexes. */
export function mergeSegments(segments: Recognition[]): Recognition | null {
  const withSigns = segments.filter((s) => s.signs.length > 0);
  if (withSigns.length === 0) return null;
  if (withSigns.length === 1) return withSigns[0];
  let index = 0;
  return {
    segment_id: withSigns[0].segment_id,
    duration_s: Math.min(40, withSigns.reduce((sum, s) => sum + s.duration_s, 0)),
    model_version: withSigns[withSigns.length - 1].model_version,
    signs: withSigns.flatMap((s) => s.signs.map((sign) => ({ ...sign, index: index++ }))),
    removed: withSigns.flatMap((s) => s.removed),
    pauses: withSigns.flatMap((s) => s.pauses),
  };
}

/** The recognition the deaf person confirmed: each picked alternative replaces the sign it stood for. */
export function confirmedRecognition(recognition: Recognition, picks: Record<number, string>): Recognition {
  return {
    ...recognition,
    signs: recognition.signs.map((sign) => {
      const pickedId = picks[sign.index];
      const alt = pickedId && pickedId !== sign.gloss_id ? sign.alternatives.find((a) => a.gloss_id === pickedId) : undefined;
      if (!alt) return sign;
      return {
        ...sign,
        gloss: alt.gloss,
        gloss_id: alt.gloss_id,
        confidence: alt.p,
        // The signer chose this meaning, so it is no longer the recogniser's guess.
        uncertain: false,
        alternatives: [{ gloss: sign.gloss, gloss_id: sign.gloss_id, p: sign.confidence }, ...sign.alternatives.filter((a) => a !== alt)].slice(0, 3),
      };
    }),
  };
}
