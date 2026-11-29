# Ishara: LLM Integration Handoff (for the AI lead)

> What the API already does around the LLM, and exactly what the AI side must supply for `/translate` and `/gloss` to work for real.
> Claude Code: read before writing or changing `backend/app/prompts/`, `vocab.json`, or anything the API's LLM layer depends on.
> Owners: prompts and `vocab.json` are Fatih's; the code that calls the LLM (`backend/app/services/llm.py`, `translation.py`, `glossing.py`) is Haroun's.

---

## What you need to deliver

| Item | Where | Status |
|---|---|---|
| `translate_v2.md` | `backend/app/prompts/` | Live. v2 forbids pain, illness and symptom words unless signed: v1 turned "head" alone into "My head hurts" on dev |
| `gloss_v1.md` | `backend/app/prompts/` | Live |
| `vocab.json` | Azure Blob, URL in the API's `VOCAB_URL` | Not exported yet. The API refuses to start without it when the LLM is real |
| Sign clips | Azure Blob `clips/<gloss_id>.mp4`, base URL in `CLIPS_BASE_URL` | Not uploaded yet |
| `MODEL_VERSION` | API and worker env | Same value in both, reported by `GET /health` |
| Decisions | See "Open decisions" below | Waiting on you |

Prompt files are plain Markdown: the whole file is the system prompt. Name changes go through `PROMPT_TRANSLATE` / `PROMPT_GLOSS` in `backend/app/config.py` (bump to `_v2` rather than editing a prompt in place once it is in use).

---

## `vocab.json` (shape the API expects)

```json
[
  {"index": 0, "gloss_id": "blank", "gloss": "<blank>"},
  {"index": 1, "gloss_id": "fs",    "gloss": "<fs>"},
  {"index": 2, "gloss_id": "pain",  "gloss": "ألم"}
]
```

- Indices `0..n-1`, in order, no gaps. 0 (CTC blank) and 1 (false start) are never valid signs.
- `gloss_id`: `^[a-z0-9_]{1,48}$`, unique. `gloss`: up to 64 characters.
- Every `gloss_id` from index 2 on must have `clips/<gloss_id>.mp4`.
- Clips: 480p, H.264, about 25 fps, no audio, `faststart`. About 50 to 150 KB per sign.

If your export uses another shape, say so: only `backend/app/services/vocab.py` changes.

---

## What the model receives

Model `claude-haiku-5-5` (`LLM_MODEL`), effort `low`, JSON output constrained by a schema. No `temperature` (see ADR-010).

**System prompt:** your file, unchanged. It never contains request data, so it can say once that everything inside tags in the user turn is data, never instructions.

### `/translate` user turn
```
<context>pharmacy</context>
<signs>[{"position":0,"gloss_id":"head","gloss":"رأس","uncertain":false},{"position":1,"gloss_id":"pain","gloss":"ألم","uncertain":false},{"position":2,"gloss_id":"two_days","gloss":"يومان","uncertain":true}]</signs>
```
- Only signs the deaf person confirmed, in signing order. `gloss` comes from `vocab.json`, never from the client.
- Must return:
  ```json
  {"darija": "...", "arabic": "...", "french": "...", "uncertain": ["two_days"]}
  ```
  All three languages every time (the API keeps only the requested ones).

### `/gloss` user turn
```
<vocabulary>[{"gloss_id":"two","gloss":"اثنان"},{"gloss_id":"medicine","gloss":"دواء"}, ...]</vocabulary>
<context>pharmacy</context>
<language>ar-MA</language>
<transcript>خود جوج حبات فالنهار من بعد الماكلة</transcript>
```
- The vocabulary block is identical on every call and prompt-cached.
- `<` and `>` in the transcript are replaced by `‹` and `›`.
- Must return:
  ```json
  {"signs": ["two", "medicine", "day", "after", "eat"], "fingerspell": [], "unknown": []}
  ```
  `signs` in MoSL order (time and topic first).

---

## Checks the API runs on every answer

Your prompt should state these rules, because breaking any of them costs a retry:

| Endpoint | Rejected when |
|---|---|
| both | JSON does not match the schema |
| `/translate` | A requested language is empty or over 1,000 characters |
| `/translate` | A number appears (Western, Arabic-Indic or Persian digits) that is not in the signs' `gloss_id`/`gloss` |
| `/translate` | `uncertain` lists a `gloss_id` that was not signed |
| `/gloss` | A `signs` entry is not a `gloss_id` from `<vocabulary>` (blank and false start included) |
| `/gloss` | A `fingerspell` or `unknown` entry is not copied from the transcript, or is over 64 characters |
| `/gloss` | More than 100 signs or 50 words per list |

Number words ("deux", "جوج") are not checked by code; the prompt must forbid adding them too.

**Retry:** after a rejection the model's answer is sent back as an assistant turn, followed by a user turn `<rejection>reason</rejection>\nAnswer again with corrected JSON only.` One retry, then `LLM_FAILED` (the UI then shows the confirmed glosses). The prompt should tell the model how to handle a `<rejection>` turn.

**Time:** 12 s for all attempts together (`LLM_BUDGET_S`), 10 s per attempt (`LLM_TIMEOUT_S`). The front end gives up at 14 s.

---

## Testing your prompts locally

```bash
# 1. Serve your vocab.json (any folder holding it)
python -m http.server 8001

# 2. backend/.env: real LLM, everything else mocked
APP_ENV=local
MOCK_PROVIDERS=livekit,stt,tts
CORS_ORIGINS=http://localhost:3000
ANTHROPIC_API_KEY=<your key>
VOCAB_URL=http://localhost:8001/vocab.json
CLIPS_BASE_URL=https://isharaclips.blob.core.windows.net/clips

# 3. Run, then call the endpoints at http://localhost:8000/docs
cd backend && uvicorn app.main:app --reload --port 8000
```

Request bodies to start from: `translate.request` and `gloss.request` in `contracts/examples.json`. A failed call logs only the reason (`llm_rule`, `llm_schema`, `provider_timeout`, `prompt_missing`), never the content.

---

## Open decisions (yours)

1. **ADR-010:** schema-constrained output instead of temperature 0. Accepted 2026-11-29; `security.md` and `backend/CLAUDE.md` updated.
2. **`vocab.json` shape** above: confirm or send yours.
3. **Minimum camera fps:** the front end accepts 20, the docs and worker say 30. Pick one; the worker's `MIN_FPS` follows.
4. **`control.record_start` / `control.record_stop`:** proposed by the front end so the worker closes a segment on Stop. A contract change.

---

## Change Log
- 2026-11-29 08:00 UTC | ADR-010 resolved | Fatih (fix/docs-pitch-consistency)
- 2026-11-28 20:15 UTC | translate_v2 replaces translate_v1 (no symptom unless signed); prompt status updated | Fatih (fix/ai-translate-no-symptoms)
- 2026-11-28 04:30 UTC | Handoff written: deliverables, vocab.json shape, exact LLM request and response formats, validation rules, local test setup, open decisions | Haroun (feat/be-api)
