import type { components } from "./schema";

type S = components["schemas"];

export type ErrorCode = S["ErrorCode"];
export type ContextId = S["ContextId"];
export type Context = S["Context"];
export type Session = S["Session"];
export type OutputLang = S["OutputLang"];
export type SpeechLang = S["SpeechLang"];
export type Recognition = S["Recognition"];
export type RecognizedSign = S["RecognizedSign"];
export type Translation = S["Translation"];
export type AsrResponse = S["AsrResponse"];
export type GlossResponse = S["GlossResponse"];
export type GlossSign = S["GlossSign"];
export type Phrase = S["Phrase"];
export type WorkerMessage = S["WorkerMessage"];
export type BrowserMessage = S["BrowserMessage"];
export type QualityReason = S["QualityWarning"]["data"]["reason"];

/** The only shape the UI sees for a failed call. `NETWORK` covers requests that never got an answer. */
export class ApiError extends Error {
  constructor(
    readonly code: ErrorCode | "NETWORK",
    readonly requestId?: string,
  ) {
    super(code);
    this.name = "ApiError";
  }
}

export function asApiError(error: unknown): ApiError {
  return error instanceof ApiError ? error : new ApiError("INTERNAL_ERROR");
}

export interface IsharaApi {
  contexts(): Promise<Context[]>;
  phrases(context: ContextId): Promise<Phrase[]>;
  createSession(context: ContextId, outputLang: OutputLang): Promise<Session>;
  translate(recognition: Recognition, context: ContextId, targets: OutputLang[]): Promise<Translation>;
  tts(text: string, lang: OutputLang): Promise<Blob>;
  asr(audio: Blob, lang: SpeechLang): Promise<AsrResponse>;
  gloss(text: string, lang: SpeechLang, context: ContextId): Promise<GlossResponse>;
}
