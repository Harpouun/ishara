# Ishara: API & Message Contract

> Source of truth for every HTTP endpoint and every data-channel message between front end, API and worker.
> Claude Code: read before changing any route, request/response model, or LiveKit message. Changing this contract is a sensitive surface: confirm first.
> The machine-readable copy is `contracts/openapi.json` (routes and data-channel message schemas) plus `contracts/examples.json` (one example per request, response, error and message). `python contracts/validate.py` checks they agree. Those files, this doc and the code must agree; the JSON files win if they conflict with this doc.
> Contract first: the front end generates types from `contracts/openapi.json` and the backend implements it. Neither waits for the other.

---

## Rules

- Base path `/api/v1`. JSON in and out (except the `/asr` upload and `/tts` audio). UTF-8.
- Field names `snake_case`. Times in seconds as floats (`start_s`). Timestamps ISO 8601 UTC.
- Language codes: output `darija | arabic | french`; speech input `ar-MA | fr-FR`.
- Every error, every endpoint: HTTP 4xx/5xx with
  ```json
  {"error": {"code": "ASR_FAILED", "message": "Human-readable, no internals", "request_id": "req_8f2c"}}
  ```
- **Change process:** open a PR that edits `contracts/openapi.json`, `contracts/examples.json` and this doc together, and run `python contracts/validate.py`. Needs Fatih plus the owner on each side (Haroun for API/worker, Zakaria for front end). Front end regenerates types with `npm run gen:api` in the same or a follow-up PR. Prefer additive changes (new optional field) over breaking ones.

### Error codes

| Code | HTTP | When |
|---|---|---|
| `VALIDATION_ERROR` | 422 | Body or params fail validation |
| `PAYLOAD_TOO_LARGE` | 413 | Audio over 2 MB / 30 s, body over limit |
| `UNSUPPORTED_MEDIA` | 415 | Audio not webm/ogg/wav |
| `RATE_LIMITED` | 429 | Over the endpoint limit |
| `UNKNOWN_CONTEXT` | 404 | Context id not in `contexts.json` |
| `ASR_FAILED` | 502 | Azure Speech error or empty transcript |
| `LLM_FAILED` | 502 | LLM error, timeout, or output failing validation after one retry |
| `TTS_FAILED` | 502 | ElevenLabs error |
| `LIVEKIT_FAILED` | 502 | Room or token creation failed |
| `INTERNAL_ERROR` | 500 | Anything else (details only in server logs, without content) |

---

## HTTP endpoints

| Method + path | Request | Response | Notes |
|---|---|---|---|
| `GET /health` | | `{"status":"ok","version":"0.1.0","model_version":"..."}` | No rate limit |
| `GET /contexts` | | `[{"id":"pharmacy","label":{"darija","arabic","french"},"icon":"pill"}]` | From `contexts.json` |
| `POST /sessions` | `{"context":"pharmacy","output_lang":"darija"}` | `{"session_id","livekit_url","token","room","expires_at"}` | Creates room, dispatches worker |
| `POST /translate` | `{"recognition":{...},"context":"pharmacy","targets":["darija","arabic","french"]}` | `{"darija","arabic","french","uncertain":[...]}` | Uses confirmed signs only |
| `POST /tts` | `{"text":"...","lang":"darija"}` | `audio/mpeg` stream | Text max 500 chars |
| `POST /asr` | multipart: `audio` (webm/ogg/wav, max 30 s, 2 MB), `lang` (`ar-MA`/`fr-FR`) | `{"text","lang","confidence"}` | Audio discarded after transcription |
| `POST /gloss` | `{"text":"...","lang":"ar-MA","context":"pharmacy"}` | `{"text_display","signs":[{"gloss","gloss_id","clip_url"}],"fingerspell":[...],"unknown":[...]}` | Glosses only from `vocab.json` |
| `GET /phrases/{context}` | | `[{"id","icon","darija","arabic","french"}]` | Cached offline by the PWA |

`recognition` in `/translate` is the recognition JSON below after the deaf person's confirmation (alternatives they picked replace the original gloss).

---

## Recognition JSON

Produced by the worker for each segment. The only interface between AI and the rest of the system.

```json
{
  "segment_id": "seg_0007",
  "duration_s": 28.4,
  "model_version": "isolated-a-0.3",
  "signs": [
    {"index": 0, "gloss": "ألم", "gloss_id": "pain", "start_s": 1.2, "end_s": 1.9,
     "confidence": 0.94, "uncertain": false,
     "alternatives": [{"gloss": "رأس", "gloss_id": "head", "p": 0.03}]}
  ],
  "removed": [{"start_s": 5.0, "end_s": 5.4, "reason": "false_start"}],
  "pauses":  [{"start_s": 9.8, "end_s": 12.0}]
}
```

- `uncertain` is true when `confidence` is below the threshold in the model manifest.
- `alternatives`: top-3 excluding the chosen gloss, sorted by `p`.
- `removed.reason`: `false_start | repetition | no_sign`. `no_sign` covers raised hands too short to be a sign and movements the recogniser rejects as no vocabulary sign (no hand seen, or best score below the manifest's `score_floor`); rejected pieces never appear in `signs`, and `signs[].index` stays 0..n-1. Schema unchanged.

---

## Data-channel messages (LiveKit, topic `ishara`, reliable)

Every message uses one envelope: `{"v": 1, "type": "<type>", "data": {...}}`. The "Payload" column below is the `data` object. Schemas: `WorkerMessage` and `BrowserMessage` in `contracts/openapi.json`.

Worker to browser:

| `type` | Payload | When |
|---|---|---|
| `worker.ready` | `{"model_version"}` | Worker joined and model loaded |
| `signing.started` | `{"segment_id","t"}` | Hands rose |
| `signing.ended` | `{"segment_id","t"}` | Hands dropped or still about 1.5 s |
| `recognition.partial` | recognition JSON (may be incomplete) | Optional, during signing |
| `recognition.final` | recognition JSON | After `signing.ended` |
| `quality.warning` | `{"reason":"low_fps"\|"no_person"\|"hands_out_of_frame"\|"too_dark","measured_fps"?}` | Input below what the model needs |
| `error` | `{"code":"MODEL_LOAD_FAILED"\|"PIPELINE_FAILED"\|"INTERNAL_ERROR","message"}` | Worker-side failure |

Browser to worker:

| `type` | Payload | When |
|---|---|---|
| `control.reset` | `{}` | Discard current segment |
| `control.context` | `{"context"}` | Context changed mid-conversation |

Unknown `type` values or `v` other than 1 are ignored and logged by type only.

---

## LLM output schemas (validated server-side)

- `/translate`: `{"darija": str, "arabic": str, "french": str, "uncertain": [gloss_id]}`. Reject if any number in the output does not appear in the input signs.
- `/gloss`: `{"signs": [gloss_id], "fingerspell": [str], "unknown": [str]}`. Reject any `gloss_id` not in `vocab.json`.
On rejection: retry once with the validation error appended, then return `LLM_FAILED`.

---

## Change Log
- 2026-11-28 19:30 UTC | Documented when the recogniser emits removed no_sign; openapi.json unchanged | Fatih (fix/ai-open-set-rejection, after Haroun's end-to-end findings)
- 2026-11-28 03:30 UTC | examples.json: sixth context `public` ("Lieu public"); Darija labels use Arabic place names instead of French loanwords. Proposed by Zakaria, approved by Fatih; backend serves it from app/data | Haroun (feat/be-api) |
- 2026-11-28 00:50 UTC | Added machine-readable contract (contracts/openapi.json, examples.json, validate.py); data-channel envelope {v, type, data}; worker error codes; measured_fps on quality.warning | Fatih review
- 2026-11-28 00:30 UTC | Contract v1 seeded: added /sessions, /contexts, /tts and the data-channel protocol; /recognize removed (recognition runs in the worker over LiveKit) | Fatih
