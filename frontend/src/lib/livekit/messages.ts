import { z } from "zod";
import type { BrowserMessage, Recognition, WorkerMessage } from "@/lib/api/types";

// Runtime mirror of WorkerMessage / BrowserMessage in contracts/openapi.json. The `satisfies` checks keep
// these schemas and the generated types from drifting apart: a contract change breaks the build here.

const glossId = z.string().regex(/^[a-z0-9_]{1,48}$/);
const seconds = z.number().nonnegative();

const recognition = z.strictObject({
  segment_id: z.string().max(32),
  duration_s: z.number().min(0).max(40),
  model_version: z.string().max(48),
  signs: z
    .array(
      z.strictObject({
        index: z.number().int().nonnegative(),
        gloss: z.string().max(64),
        gloss_id: glossId,
        start_s: seconds,
        end_s: seconds,
        confidence: z.number().min(0).max(1),
        uncertain: z.boolean(),
        alternatives: z
          .array(z.strictObject({ gloss: z.string().max(64), gloss_id: glossId, p: z.number().min(0).max(1) }))
          .max(3),
      }),
    )
    .max(200),
  removed: z
    .array(z.strictObject({ start_s: seconds, end_s: seconds, reason: z.enum(["false_start", "repetition", "no_sign"]) }))
    .max(200),
  pauses: z.array(z.strictObject({ start_s: seconds, end_s: seconds })).max(200),
}) satisfies z.ZodType<Recognition>;

const envelope = <T extends string, D extends z.ZodType>(type: T, data: D) =>
  z.strictObject({ v: z.literal(1), type: z.literal(type), data });

const segmentEvent = z.strictObject({ segment_id: z.string().max(32), t: seconds });

export const workerMessage = z.discriminatedUnion("type", [
  envelope("worker.ready", z.strictObject({ model_version: z.string().max(48) })),
  envelope("signing.started", segmentEvent),
  envelope("signing.ended", segmentEvent),
  envelope("recognition.partial", recognition),
  envelope("recognition.final", recognition),
  envelope(
    "quality.warning",
    z.strictObject({
      reason: z.enum(["low_fps", "no_person", "hands_out_of_frame", "too_dark"]),
      measured_fps: z.number().nonnegative().optional(),
    }),
  ),
  envelope(
    "error",
    z.strictObject({
      code: z.enum(["MODEL_LOAD_FAILED", "PIPELINE_FAILED", "INTERNAL_ERROR"]),
      message: z.string().max(300),
    }),
  ),
]) satisfies z.ZodType<WorkerMessage>;

/** Decodes one data-channel payload. Unknown types, other protocol versions and malformed JSON return null. */
export function parseWorkerMessage(payload: Uint8Array): WorkerMessage | null {
  let json: unknown;
  try {
    json = JSON.parse(new TextDecoder().decode(payload));
  } catch {
    return null;
  }
  const result = workerMessage.safeParse(json);
  if (result.success) return result.data;
  if (process.env.NODE_ENV !== "production") {
    // Type only: payloads can carry recognised signs, which never go to logs.
    const type = typeof json === "object" && json !== null && "type" in json ? String(json.type) : "unknown";
    console.warn(`[ishara] ignored data-channel message of type "${type}"`);
  }
  return null;
}

export function encodeBrowserMessage(message: BrowserMessage): Uint8Array<ArrayBuffer> {
  return new TextEncoder().encode(JSON.stringify(message));
}
