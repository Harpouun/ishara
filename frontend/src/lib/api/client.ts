import createClient from "openapi-fetch";
import { API_ORIGIN } from "@/lib/settings";
import type { components, paths } from "./schema";
import { ApiError, type ErrorCode, type IsharaApi } from "./types";

/** Per-route budgets sit just above the backend's provider timeouts (LLM 10 s, STT 15 s, TTS 10 s). */
const TIMEOUT_MS = { quick: 8_000, llm: 14_000, speech: 20_000 } as const;

const ERROR_CODES: readonly ErrorCode[] = [
  "VALIDATION_ERROR",
  "PAYLOAD_TOO_LARGE",
  "UNSUPPORTED_MEDIA",
  "RATE_LIMITED",
  "UNKNOWN_CONTEXT",
  "ASR_FAILED",
  "LLM_FAILED",
  "TTS_FAILED",
  "LIVEKIT_FAILED",
  "INTERNAL_ERROR",
];

const client = createClient<paths>({ baseUrl: API_ORIGIN });

/** A proxy or gateway can answer with HTML; only a body in the contract error format is trusted. */
function toApiError(body: unknown): ApiError {
  const err = (body as Partial<components["schemas"]["Error"]> | undefined)?.error;
  if (err && ERROR_CODES.includes(err.code)) return new ApiError(err.code, err.request_id);
  return new ApiError("INTERNAL_ERROR");
}

async function call<T>(run: () => Promise<{ data?: T; error?: unknown; response: Response }>): Promise<T> {
  let result: Awaited<ReturnType<typeof run>>;
  try {
    result = await run();
  } catch {
    throw new ApiError("NETWORK");
  }
  if (result.response.ok && result.data !== undefined) return result.data;
  throw toApiError(result.error);
}

export const httpApi: IsharaApi = {
  contexts: () => call(() => client.GET("/api/v1/contexts", { signal: AbortSignal.timeout(TIMEOUT_MS.quick) })),

  phrases: (context) =>
    call(() =>
      client.GET("/api/v1/phrases/{context}", {
        params: { path: { context } },
        signal: AbortSignal.timeout(TIMEOUT_MS.quick),
      }),
    ),

  createSession: (context, outputLang) =>
    call(() =>
      client.POST("/api/v1/sessions", {
        body: { context, output_lang: outputLang },
        signal: AbortSignal.timeout(TIMEOUT_MS.quick),
      }),
    ),

  translate: (recognition, context, targets) =>
    call(() =>
      client.POST("/api/v1/translate", {
        body: { recognition, context, targets },
        signal: AbortSignal.timeout(TIMEOUT_MS.llm),
      }),
    ),

  tts: (text, lang) =>
    call(() =>
      client.POST("/api/v1/tts", {
        body: { text, lang },
        parseAs: "blob",
        signal: AbortSignal.timeout(TIMEOUT_MS.speech),
      }),
    ),

  asr: (audio, lang) =>
    call(() =>
      client.POST("/api/v1/asr", {
        // The generated type models the file part as a string; the serializer sends the real Blob.
        body: { audio: "", lang },
        bodySerializer: () => {
          const form = new FormData();
          form.append("audio", audio, `speech.${extensionFor(audio.type)}`);
          form.append("lang", lang);
          return form;
        },
        signal: AbortSignal.timeout(TIMEOUT_MS.speech),
      }),
    ),

  gloss: (text, lang, context) =>
    call(() =>
      client.POST("/api/v1/gloss", {
        body: { text, lang, context },
        signal: AbortSignal.timeout(TIMEOUT_MS.llm),
      }),
    ),
};

function extensionFor(mime: string): string {
  if (mime.includes("ogg")) return "ogg";
  if (mime.includes("wav")) return "wav";
  return "webm";
}
