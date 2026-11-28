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
| 1 | High | **MoSL data is thin.** Public datasets only. MSL (Maarouf, Mendeley v1 zip) gives 1,029 single-word clips for 913 glosses; only 124 glosses have 2+ clips. MoSL (Ben Zaid) videos are not distributed (CSV only). Accuracy on the MSL test half, 12-sign rounds: 64% top-1 (`isolated-a-0.4`); the top-3 chips and the confirm step carry the demo | `ai/` | Vocabulary limited to 12 signs (`ai/configs/vocab-v1.json`). Next: request the MoSL videos from Ben Zaid et al.; `ai/reports/vocab_counts.csv` lists every gloss |
| 2 | High | **GPU host not chosen.** Worker cannot be deployed with GPU until Fatih decides | `worker/`, infra | Worker image must run on CPU (`DEVICE=cpu`) so local dev and a CPU fallback work |
| 4 | Medium | **No held-out MoSL signer.** MSL signers are unidentified, so MSL numbers are leave-one-clip-out, not guaranteed held-out signer | `ai/` | Unseen-signer numbers come from the other sign languages (`ishara.eval --test minds`). MSL numbers use a fixed calibration/test split by gloss (`ishara.data.splits`, ADR-013) and say they are not held-out signer |
| 5 | Medium | **Clip library rights.** MSL clips were collected from online videos | `ai/`, `frontend/` | CC BY 4.0 credit in the app's About screen and README; check original sources before any public deployment beyond the demo |
| 6 | Low | **Name overlap** with Isharatech (Cadi Ayyad) | pitch | Team kept "Ishara". The pitch acknowledges Isharatech by name |
| 7 | Low | **Darija STT quality unknown** (Azure `ar-MA`) | `backend/` | Typed input is the fallback path in the UI |
| 8 | High | **Fast transcription `ar-MA` not verified.** `/asr` uses Azure fast transcription (ADR-009); locale and region support are untested with a real key | `backend/app/services/stt.py` | The first call with the dev key settles it. Fallback: short-audio REST with ogg/opus |
| 9 | High | **LLM prompts not written.** `/translate` and `/gloss` return `LLM_FAILED` (logged `prompt_missing`) until `backend/app/prompts/translate_v1.md` and `gloss_v1.md` exist. Mock mode is unaffected | `backend/app/prompts/` (Fatih) | Prompts follow the request format in `architecture.md`, "API implementation" |
| 10 | Medium | **`vocab.json` shape assumed** as an array of `{"index","gloss_id","gloss"}` | `backend/app/services/vocab.py`, `ai/` export | Fatih to confirm or change the export; the API refuses to start on a mismatch |
| 11 | Medium | **"Temperature 0" cannot be sent to Claude Haiku 5.5** (400 on non-default sampling); replaced by schema-constrained output (ADR-010) | `security.md`, `backend/CLAUDE.md` | Fatih to approve ADR-010 and update both rule lines |
| 12 | Medium | **Browser token has `canSubscribe: false`** (minimum grant for counter mode); worker data messages are expected to arrive regardless | `backend/app/services/livekit.py` | Confirm `worker.ready` reaches the browser on the dev LiveKit project; if not, enable subscribe and record why |
| 13 | Low | **`requirements.lock` omits `uvloop`.** It is resolved for Linux CPython 3.11 with pip `--platform`, but environment markers are evaluated on the machine running pip, so the Linux-only extra is skipped; uvicorn uses asyncio's loop | `backend/requirements.lock`, `backend/Dockerfile` | Resolve on a Linux runner if event-loop speed ever matters |
| 14 | Medium | **Dev runs LiveKit, the LLM and TTS as mocks** until their keys exist (`MOCK_PROVIDERS=livekit,llm,tts` on `ishara-api-dev`). Contexts, phrases and real Azure speech to text work; the camera flow cannot connect to LiveKit | Azure dev environment | Add each key as a Container Apps secret and drop it from `MOCK_PROVIDERS` |
| 15 | Low | **`frontend/staticwebapp.config.json` is no longer used.** Its headers now live in `infra/web/security-headers.conf` (ADR-014) | `frontend/`, `infra/web/` | Zakaria to remove the file; header changes go in `infra/web/` |
| 16 | Medium | **Signs must be separated by a brief hands-down pause.** Without a pause the sign error rate is 47% against 28% with one (`ai/reports/eval-2026-11-28.md`) | `ai/`, `frontend/` | UI instruction "lower your hands after each sign" (Zakaria). CTC once continuous MoSL data exists |
| 17 | Medium | **Pre-training data licences unconfirmed** (KSL, MINDS-Libras, LIBRAS-UFOP, INCLUDE-50 via Hugging Face) | `ai/` | Fine for the demo; confirm before public release; credits in the model manifest |
| 18 | High | **Worker not yet run against LiveKit with a real model.** `worker/` is implemented and unit-tested on synthetic keypoints and a tiny ONNX model; no end-to-end run with the dev LiveKit project, the exported model and a phone camera yet, so CPU fps and end-of-signing to `recognition.final` latency are unmeasured | `worker/` | Run `python -m worker dev`, sign 3 known signs, record the latency (worker/CLAUDE.md, "Verify") |
| 20 | Medium | **Rejection trades a few right answers for far fewer invented ones.** Since `isolated-a-0.3` a movement matching no vocabulary sign is removed as `no_sign` instead of guessed. MSL test half, 12-sign rounds (`isolated-a-0.4`): 88% of right answers kept, 83% of wrong answers and 85% of signs outside the vocabulary rejected; inputs with no hands always rejected (`ai/reports/eval-2026-11-28.md` section 2) | `ai/` | The deaf person re-signs or uses the phrase grid. `SCORE_FLOOR_KEEP` in `ai/src/ishara/config.py` moves the balance; re-export to apply |
| 21 | Medium | **Enrolled signs depend on the enrolled signer.** Signs added from recordings (`ishara.data.references`, ADR-017) are recognised best for the person who recorded them; for anyone else they rest on one person's clips. Words MSL lacks (pain, fever, numbers, yes, no) are signed as the enrolled signer signs them | `ai/` | Say so in the demo and pitch; report enrolled-signer checks separately from MSL test-half numbers; enrol more signers, ideally deaf MoSL signers, before real use |
| 22 | High | **vocab-v2 mixes two sign languages.** Pain, headache, fever, sick, two and three are Arabic Sign Language signs from KArSL (Saudi signers), not MoSL; a Moroccan deaf person may sign them differently and their playback clips are skeletons | `ai/` | Demo signer copies the shown signs; say so in the pitch. Replace with MoSL signs from Ben Zaid et al. (requested) or recorded with deaf MoSL signers |

---

## Intentional Decisions: Do Not Change Without Explicit Instruction

- **Recognition runs on the server, not on the phone.** Full-quality models, consistent results across cheap phones. Do not move MediaPipe or the recogniser into the browser.
- **Camera: ask for 30 fps, measure, block only a frozen camera.** Live tests: a phone delivered 25 fps indoors and a laptop webcam 15 fps in dim light (auto-exposure); the MoSL training videos are 25 fps. The browser asks for `ideal: 30`, tunes exposure and focus per device, measures the delivered rate after a warm-up, tries 720p, 480p and 360p (stopping as soon as a smaller size brings no gain) and keeps the best. Under 20 fps recording still works with a non-blocking "more light helps" hint; only under 10 fps does the "device too slow" screen appear. **AI: confirm the recogniser handles 10 to 30 fps input** (resample by timestamp if it assumes a fixed rate).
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
- 2026-11-28 23:30 UTC | Added #22 vocab-v2 mixes MoSL and KArSL signs | Fatih (feat/ai-enrolled-references)
- 2026-11-28 22:30 UTC | Added #21 enrolled signs depend on the enrolled signer | Fatih (feat/ai-enrolled-references)
- 2026-11-28 21:00 UTC | Removed #19 portrait framing (fixed by feature version 2, ADR-016); #1 and #20 numbers for isolated-a-0.4 | Fatih (fix/ai-portrait-aspect)
- 2026-11-28 19:30 UTC | Added #20 rejection trade-off (measured) | Fatih (fix/ai-open-set-rejection, after Haroun's end-to-end findings)
- 2026-11-28 15:10 UTC | Added #19 portrait/landscape framing (measured; #11 on the branch) | Fatih (feat/ai-recogniser)
- 2026-11-28 14:50 UTC | #18 narrowed (#10 on the branch): worker implemented, live end-to-end run still pending | Haroun (feat/wk-plumbing)
- 2026-11-28 14:45 UTC | #1 accuracy updated to the clean test half (isolated-a-0.2); #4 references the fixed split | Fatih (feat/ai-recogniser)
- 2026-11-28 13:30 UTC | #1 updated with real counts and accuracy; #3 fixed (features re-extracted from MSL videos); #4 reworded; added #16 pause requirement, #17 pre-training licences, #18 worker missing (numbered 8 to 10 on the branch) | Fatih (feat/ai-recogniser)
- 2026-11-28 13:12 UTC | Camera no longer blocks 10 to 20 fps (laptop webcam at 15 fps): recording allowed with a light hint; hard floor 10 fps; AI to confirm 10 to 30 fps input | Zakaria
- 2026-11-28 05:30 UTC | Added #14 (dev mocks) and #15 (Static Web Apps config unused) | Haroun (feat/be-api)
- 2026-11-28 03:30 UTC | `public` context added to the supported list, approved by Fatih | Haroun (feat/be-api) |
- 2026-11-28 02:45 UTC | Camera floor lowered from 30 to 20 fps (measured), after live phone tests; AI to confirm 20 to 30 fps input | Zakaria
- 2026-11-28 02:10 UTC | Added #8 to #13 from the backend build (fast transcription locale, missing prompts, vocab shape, temperature, subscribe grant, lockfile platform) | Haroun (feat/be-api)
- 2026-11-28 00:50 UTC | 30 fps rule clarified (measure, never hard min) | Fatih review
- 2026-11-28 00:30 UTC | Initial issues, intentional decisions and deferred list from team decisions D1 to D15 | Fatih
