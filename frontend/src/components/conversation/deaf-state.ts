import type { QualityReason, Recognition, WorkerMessage } from "@/lib/api/types";
import type { CameraFailure } from "@/lib/i18n/messages";

type WorkerErrorCode = Extract<WorkerMessage, { type: "error" }>["data"]["code"];

export type DeafPhase =
  | { kind: "camera" }
  | { kind: "camera_failed"; failure: CameraFailure; fps?: number }
  | { kind: "connecting" }
  | { kind: "connect_failed" }
  | { kind: "waiting_worker" }
  | { kind: "ready" }
  | { kind: "signing"; partial: Recognition | null }
  | { kind: "reading" }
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
  | { type: "camera_ok" }
  | { type: "connected" }
  | { type: "connect_failed" }
  | { type: "worker"; message: WorkerMessage }
  | { type: "pick"; index: number; glossId: string }
  | { type: "send" }
  | { type: "send_failed" }
  | { type: "sent"; text: string }
  | { type: "redo" }
  | { type: "sent_shown" }
  | { type: "lost" };

export const initialDeafState: DeafState = { phase: { kind: "camera" }, quality: null };

/** Phases in which the person can start a new signed message. */
const CAN_SIGN = new Set<DeafPhase["kind"]>(["ready", "nothing", "worker_error", "sent", "signing", "reading"]);

export function deafReducer(state: DeafState, event: DeafEvent): DeafState {
  const { phase } = state;
  switch (event.type) {
    case "camera_failed":
      return { ...state, phase: { kind: "camera_failed", failure: event.failure, fps: event.fps } };
    case "camera_retry":
      return { ...state, phase: { kind: "camera" } };
    case "camera_ok":
      return { ...state, phase: { kind: "connecting" } };
    case "connected":
      return phase.kind === "connecting" ? { ...state, phase: { kind: "waiting_worker" } } : state;
    case "connect_failed":
      return { ...state, phase: { kind: "connect_failed" } };
    case "lost":
      return { ...state, phase: { kind: "lost" } };
    case "worker":
      return onWorker(state, event.message);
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

/** Phases a sent message must not paper over: the camera, model or connection is still unusable after it. */
const BLOCKED = new Set<DeafPhase["kind"]>(["camera_failed", "connect_failed", "model_unavailable", "lost"]);

function returnPhase(phase: DeafPhase): DeafPhase {
  if (phase.kind === "sent") return phase.after;
  return BLOCKED.has(phase.kind) ? phase : { kind: "ready" };
}

function onWorker(state: DeafState, message: WorkerMessage): DeafState {
  const { phase } = state;
  switch (message.type) {
    case "worker.ready":
      return phase.kind === "waiting_worker" ? { ...state, phase: { kind: "ready" } } : state;
    case "signing.started":
      // Tapping chips during review lifts the hands, which the worker reads as signing. A message under
      // review is never replaced by accident: the person discards it with "Sign again" first.
      return CAN_SIGN.has(phase.kind) ? { quality: null, phase: { kind: "signing", partial: null } } : state;
    case "recognition.partial":
      return phase.kind === "signing" ? { ...state, phase: { kind: "signing", partial: message.data } } : state;
    case "signing.ended":
      return phase.kind === "signing" ? { ...state, phase: { kind: "reading" } } : state;
    case "recognition.final":
      if (phase.kind !== "reading" && phase.kind !== "signing") return state;
      return message.data.signs.length === 0
        ? { ...state, phase: { kind: "nothing" } }
        : { ...state, phase: { kind: "review", recognition: message.data, picks: {}, sendFailed: false } };
    case "quality.warning":
      return { ...state, quality: { reason: message.data.reason, fps: message.data.measured_fps } };
    case "error":
      if (message.data.code === "MODEL_LOAD_FAILED") return { ...state, phase: { kind: "model_unavailable" } };
      if (phase.kind === "review" || phase.kind === "sending") return state;
      return { ...state, phase: { kind: "worker_error", code: message.data.code } };
  }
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
