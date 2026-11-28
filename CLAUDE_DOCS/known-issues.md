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
- Additional contexts beyond pharmacy, hospital, bank, administration, police
- Live streaming of partial translations (we translate per confirmed segment)
- Load testing and autoscaling policy (after the hackathon)
- Collection of our own signing dataset with deaf associations (roadmap, see issue #1)

---

## Change Log
- 2026-11-28 00:50 UTC | 30 fps rule clarified (measure, never hard min) | Fatih review
- 2026-11-28 00:30 UTC | Initial issues, intentional decisions and deferred list from team decisions D1 to D15 | Fatih
- 2026-11-28 02:45 UTC | Camera floor lowered from 30 to 20 fps (measured), after live phone tests; AI to confirm 20 to 30 fps input | Zakaria
- 2026-11-28 UTC | Camera no longer blocks 10 to 20 fps (laptop webcam at 15 fps): recording allowed with a light hint; hard floor 10 fps; AI to confirm 10 to 30 fps input | Zakaria
