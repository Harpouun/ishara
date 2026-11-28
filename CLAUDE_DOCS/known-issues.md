# Ishara: Known Issues & Intentional Decisions

> **This is a living document.** It must be kept current.
> When an issue is fixed: remove it from Active Issues immediately.
> When a new issue is found: add it with a short description and the affected file.
> When an intentional decision changes: update the section and note why.
>
> Claude Code: read this before starting any task. Do not "fix" intentional decisions without being asked.

---

## Active Issues

| # | Severity | Issue | Area | Notes |
|---|---|---|---|---|
| 1 | High | **Training data is thin.** Team decision: public datasets only. MSL (Maarouf) has about 1.1 clips per label; MoSL (Ben Zaid) videos are not on Mendeley (labels only). Few signs have enough examples to generalise to a new signer | `ai/` | Task for AI: count examples per gloss after preparation, pick the vocabulary by count, report held-out accuracy by Sat 14:00. Lead decides then whether to add team recordings |
| 2 | High | **GPU host not chosen.** Worker cannot be deployed with GPU until Fatih decides | `worker/`, infra | Worker image must run on CPU (`DEVICE=cpu`) so local dev and a CPU fallback work |
| 3 | Medium | **Face keypoints absent from MSL .npy files** | `ai/` | Re-extract all features from source videos with `ishara.features` (also removes extractor mismatch) |
| 4 | Medium | **No held-out signer outside the dataset.** Dataset signers are unidentified in MSL | `ai/` | Task for AI: define the held-out split by source video/signer where metadata allows; document the split in `decisions.md` |
| 5 | Medium | **Clip library rights.** MSL clips were collected from online videos | `ai/`, `frontend/` | CC BY 4.0 credit in the app's About screen and README; check original sources before any public deployment beyond the demo |
| 6 | Low | **Name overlap** with Isharatech (Cadi Ayyad) | pitch | Team kept "Ishara". The pitch acknowledges Isharatech by name |
| 7 | Low | **Darija STT quality unknown** (Azure `ar-MA`) | `backend/` | Typed input is the fallback path in the UI |
| 8 | High | **Fast transcription `ar-MA` not verified.** `/asr` uses Azure fast transcription (ADR-009); locale and region support are untested with a real key | `backend/app/services/stt.py` | The first call with the dev key settles it. Fallback: short-audio REST with ogg/opus |
| 9 | High | **LLM prompts not written.** `/translate` and `/gloss` return `LLM_FAILED` (logged `prompt_missing`) until `backend/app/prompts/translate_v1.md` and `gloss_v1.md` exist. Mock mode is unaffected | `backend/app/prompts/` (Fatih) | Prompts follow the request format in `architecture.md`, "API implementation" |
| 10 | Medium | **`vocab.json` shape assumed** as an array of `{"index","gloss_id","gloss"}` | `backend/app/services/vocab.py`, `ai/` export | Fatih to confirm or change the export; the API refuses to start on a mismatch |
| 11 | Medium | **"Temperature 0" cannot be sent to Claude Haiku 5.5** (400 on non-default sampling); replaced by schema-constrained output (ADR-010) | `security.md`, `backend/CLAUDE.md` | Fatih to approve ADR-010 and update both rule lines |
| 12 | Medium | **Browser token has `canSubscribe: false`** (minimum grant for counter mode); worker data messages are expected to arrive regardless | `backend/app/services/livekit.py` | Confirm `worker.ready` reaches the browser on the dev LiveKit project; if not, enable subscribe and record why |
| 14 | Medium | **Dev runs LiveKit, the LLM and TTS as mocks** until their keys exist (`MOCK_PROVIDERS=livekit,llm,tts` on `ishara-api-dev`). Contexts, phrases and real Azure speech to text work; the camera flow cannot connect to LiveKit | Azure dev environment | Add each key as a Container Apps secret and drop it from `MOCK_PROVIDERS` |
| 15 | Low | **`frontend/staticwebapp.config.json` is no longer used.** Its headers now live in `infra/web/security-headers.conf` (ADR-013) | `frontend/`, `infra/web/` | Zakaria to remove the file; header changes go in `infra/web/` |
| 13 | Low | **`requirements.lock` omits `uvloop`.** It is resolved for Linux CPython 3.11 with pip `--platform`, but environment markers are evaluated on the machine running pip, so the Linux-only extra is skipped; uvicorn uses asyncio's loop | `backend/requirements.lock`, `backend/Dockerfile` | Resolve on a Linux runner if event-loop speed ever matters |

---

## Intentional Decisions: Do Not Change Without Explicit Instruction

- **Recognition runs on the server, not on the phone.** Full-quality models, consistent results across cheap phones. Do not move MediaPipe or the recogniser into the browser.
- **Minimum 30 fps capture, enforced by measurement, not by constraint.** Lower rates were ruled out by the team. The browser asks for `ideal: 30` and checks the delivered rate; a hard `min: 30` constraint is deliberately not used because it kills the camera on weak phones instead of explaining. Below 30 fps the user sees the "device too slow" screen; the worker also emits `quality.warning: low_fps`.
- **No login, no accounts.** A counter interaction must start in seconds. Access is per-conversation LiveKit tokens.
- **Nothing is stored.** No database, no recordings, no transcript logs. This is a product promise, not a missing feature.
- **No QR entry.** Either person starts the conversation and picks the context in the app.
- **Confirm step before translation.** The deaf person confirms chips before anything is spoken in their name. Do not auto-send recognition results.
- **Closed vocabulary for hearing-to-deaf.** `/gloss` may only choose glosses we have clips for; unknown words become fingerspelling or text. Do not let the LLM invent sign names.
- **Feature code lives only in `ai/src/ishara/features/`.** Duplicating it in the worker, even "temporarily", breaks train/serve parity.
- **Next.js as a static export.** Azure Static Web Apps serves it; there are no Next.js server routes. All server logic goes in the FastAPI API.
- **Text before voice.** The hearing side shows text first, then plays TTS. Never voice-only.
- **"MoSL", never "MSL", for the language.** `MSL` names the Maarouf dataset only.

---

## Deferred Features: Do Not Implement Unless Explicitly Asked

- On-device / in-browser recognition
- QR-code entry at service points
- Signing avatar (v1 plays recorded clips)
- User accounts, conversation history, saved phrases
- Analytics, session replay, error trackers that capture payloads
- Additional contexts beyond pharmacy, hospital, bank, administration, police and public (public place: anywhere that is not a specific office)
- Live streaming of partial translations (we translate per confirmed segment)
- Load testing and autoscaling policy (after the hackathon)
- Collection of our own signing dataset with deaf associations (roadmap, see issue #1)

---

## Change Log
- 2026-11-28 05:30 UTC | Added #14 (dev mocks) and #15 (Static Web Apps config unused) | Haroun (feat/be-api)
- 2026-11-28 03:30 UTC | `public` context added to the supported list, approved by Fatih | Haroun (feat/be-api) |
- 2026-11-28 02:10 UTC | Added #8 to #13 from the backend build (fast transcription locale, missing prompts, vocab shape, temperature, subscribe grant, lockfile platform) | Haroun (feat/be-api)
- 2026-11-28 00:50 UTC | 30 fps rule clarified (measure, never hard min) | Fatih review
- 2026-11-28 00:30 UTC | Initial issues, intentional decisions and deferred list from team decisions D1 to D15 | Fatih
