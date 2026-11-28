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
| 1 | High | **MoSL data is thin.** Public datasets only. MSL (Maarouf, Mendeley v1 zip) gives 1,029 single-word clips for 913 glosses; only 124 glosses have 2+ clips. MoSL (Ben Zaid) videos are not distributed (CSV only). Accuracy on the MSL test half, 12-sign rounds: 59% top-1 (`isolated-a-0.2`); the top-3 chips and the confirm step carry the demo | `ai/` | Vocabulary limited to 12 signs (`ai/configs/vocab-v1.json`). Next: request the MoSL videos from Ben Zaid et al.; `ai/reports/vocab_counts.csv` lists every gloss |
| 2 | High | **GPU host not chosen.** Worker cannot be deployed with GPU until Fatih decides | `worker/`, infra | Worker image must run on CPU (`DEVICE=cpu`) so local dev and a CPU fallback work |
| 4 | Medium | **No held-out MoSL signer.** MSL signers are unidentified, so MSL numbers are leave-one-clip-out, not guaranteed held-out signer | `ai/` | Unseen-signer numbers come from the other sign languages (`ishara.eval --test minds`). MSL numbers use a fixed calibration/test split by gloss (`ishara.data.splits`, ADR-013) and say they are not held-out signer |
| 5 | Medium | **Clip library rights.** MSL clips were collected from online videos | `ai/`, `frontend/` | CC BY 4.0 credit in the app's About screen and README; check original sources before any public deployment beyond the demo |
| 6 | Low | **Name overlap** with Isharatech (Cadi Ayyad) | pitch | Team kept "Ishara". The pitch acknowledges Isharatech by name |
| 7 | Low | **Darija STT quality unknown** (Azure `ar-MA`) | `backend/` | Typed input is the fallback path in the UI |
| 8 | Medium | **Signs must be separated by a brief hands-down pause.** Without a pause the sign error rate is 47% against 28% with one (`ai/reports/eval-2026-11-28.md`) | `ai/`, `frontend/` | UI instruction "lower your hands after each sign" (Zakaria). CTC once continuous MoSL data exists |
| 9 | Medium | **Pre-training data licences unconfirmed** (KSL, MINDS-Libras, LIBRAS-UFOP, INCLUDE-50 via Hugging Face) | `ai/` | Fine for the demo; confirm before public release; credits in the model manifest |
| 10 | High | **Worker not yet run against LiveKit with a real model.** `worker/` is implemented and unit-tested on synthetic keypoints and a tiny ONNX model; no end-to-end run with the dev LiveKit project, the exported model and a phone camera yet, so CPU fps and end-of-signing to `recognition.final` latency are unmeasured | `worker/` | Run `python -m worker dev`, sign 3 known signs, record the latency (worker/CLAUDE.md, "Verify") |
| 11 | Medium | **Portrait versus landscape framing.** MediaPipe coordinates are fractions of frame width and height, so a portrait phone frame changes vertical distances relative to the mostly landscape training video: about 6 to 7 points top-1 (`ai/reports/eval-2026-11-28.md` section 5) | `ai/` | Fix: aspect-correct coordinates at extraction (frame size is known) plus aspect augmentation in training; needs a feature version bump and re-export |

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
- Additional contexts beyond pharmacy, hospital, bank, administration, police
- Live streaming of partial translations (we translate per confirmed segment)
- Load testing and autoscaling policy (after the hackathon)
- Collection of our own signing dataset with deaf associations (roadmap, see issue #1)

---

## Change Log
- 2026-11-28 15:10 UTC | Added #11 portrait/landscape framing (measured) | Fatih (feat/ai-recogniser)
- 2026-11-28 14:50 UTC | #10 narrowed: worker implemented, live end-to-end run still pending | Haroun (feat/wk-plumbing)
- 2026-11-28 14:45 UTC | #1 accuracy updated to the clean test half (isolated-a-0.2); #4 references the fixed split | Fatih (feat/ai-recogniser)
- 2026-11-28 13:30 UTC | #1 updated with real counts and accuracy; #3 fixed (features re-extracted from MSL videos); #4 reworded; added #8 pause requirement, #9 pre-training licences, #10 worker missing | Fatih (feat/ai-recogniser)
- 2026-11-28 00:50 UTC | 30 fps rule clarified (measure, never hard min) | Fatih review
- 2026-11-28 00:30 UTC | Initial issues, intentional decisions and deferred list from team decisions D1 to D15 | Fatih
