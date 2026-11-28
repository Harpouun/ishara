import { MOCK_TIMING } from "@/lib/settings";
import examples from "./examples.json";
import type { components } from "./schema";
import { ApiError, type IsharaApi } from "./types";

type S = components["schemas"];

/** contracts/validate.py proves every example matches its schema, so typing them here is a checked claim. */
const EX = examples as unknown as {
  "contexts.response": { value: S["ContextList"] };
  "phrases.response": { value: S["PhraseList"] };
  "sessions.response": { value: S["Session"] };
  "translate.request": { value: S["TranslateRequest"] };
  "translate.response": { value: S["Translation"] };
  "asr.response": { value: S["AsrResponse"] };
  "gloss.request": { value: S["GlossRequest"] };
  "gloss.response": { value: S["GlossResponse"] };
  "dc.worker.ready": { value: S["WorkerMessage"] };
  "dc.signing.started": { value: S["WorkerMessage"] };
  "dc.signing.ended": { value: S["WorkerMessage"] };
  "dc.recognition.partial": { value: S["WorkerMessage"] };
  "dc.recognition.final": { value: S["WorkerMessage"] };
};

export const MOCK_EXAMPLES = EX;

const wait = (ms: number = MOCK_TIMING.networkMs) => new Promise((resolve) => setTimeout(resolve, ms));

const sameSigns = (a: S["Recognition"], b: S["Recognition"]) =>
  a.signs.map((s) => s.gloss_id).join() === b.signs.map((s) => s.gloss_id).join();

export const mockApi: IsharaApi = {
  async contexts() {
    await wait();
    return EX["contexts.response"].value;
  },

  async phrases() {
    await wait();
    return EX["phrases.response"].value;
  },

  async createSession() {
    await wait();
    // The example's expiry is a fixed date; a demo session must start fresh, like a real 30 minute token.
    return { ...EX["sessions.response"].value, expires_at: new Date(Date.now() + MOCK_TIMING.sessionTtlMs).toISOString() };
  },

  async translate(recognition, _context, targets) {
    await wait(MOCK_TIMING.networkMs * 2);
    // The example sentence only matches the example signs. Any other choice gets the glosses as they are,
    // so the mock never puts words in the signer's mouth either.
    if (sameSigns(recognition, EX["translate.request"].value.recognition)) {
      return EX["translate.response"].value;
    }
    const words = recognition.signs.map((s) => s.gloss).join(" ");
    const uncertain = recognition.signs.filter((s) => s.uncertain).map((s) => s.gloss_id);
    return Object.fromEntries([...targets.map((t) => [t, words]), ["uncertain", uncertain]]) as S["Translation"];
  },

  async tts() {
    await wait();
    // The contract has no audio example; the UI's text-only path is what a TTS outage looks like.
    throw new ApiError("TTS_FAILED", "req_mock_tts");
  },

  async asr() {
    await wait(MOCK_TIMING.networkMs * 2);
    return EX["asr.response"].value;
  },

  async gloss(text) {
    await wait(MOCK_TIMING.networkMs * 2);
    if (text.trim() === EX["gloss.request"].value.text) return EX["gloss.response"].value;
    return { text_display: text, signs: [], fingerspell: [], unknown: text.split(/\s+/).filter(Boolean).slice(0, 50) };
  },
};
