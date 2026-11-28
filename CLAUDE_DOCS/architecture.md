# Ishara: Architecture Reference

> Source of truth for system architecture. Update this when the architecture changes.
> Claude Code: read the relevant sections before modifying routes, the worker, LiveKit logic, features or deployment.
> Seeded from the team brief before any code existed. As code lands, replace intent with fact and keep the change log current.

---

## System Overview

```
 +--------------------------------------------------------------------------+
 | Browser PWA  (Next.js static export, Azure Static Web Apps)              |
 |  context picker . counter mode . chips + confirm . clip player . phrases |
 +-------+-------------------------------+----------------------^-----------+
         | HTTPS JSON (REST, /api/v1)    | WebRTC: camera 30fps | data channel
         |                               |                      | (worker -> browser)
         v                               v                      |
 +----------------------+        +-------------------------------+----------+
 | API  (FastAPI)       | token  | LiveKit  (Cloud for the weekend)         |
 | Azure Container Apps |------> | one room per conversation                |
 | holds all API keys   |        +---------------+--------------------------+
 +--+----+----+----+----+                        | video track (subscribe)
    |    |    |    |                             v
    |    |    |    |                 +------------------------------------+
    |    |    |    |                 | Worker  (Python, livekit-agents)   |
    |    |    |    |                 | GPU host: TBD (Fatih)              |
    |    |    |    |                 | ishara.features -> segmenter ->    |
    |    |    |    |                 | recogniser (ONNX Runtime)          |
    |    |    |    |                 +------------------------------------+
    v    v    v    v
 Claude     ElevenLabs   Azure AI Speech    Azure Blob Storage
 Haiku 5.5  (TTS)        (STT ar-MA/fr-FR)  (sign clips, model artifacts)
```

| Hop | Transport | Notes |
|---|---|---|
| Browser to API | HTTPS, JSON, `/api/v1` | CORS allowlist: the Static Web Apps origins only |
| Browser to LiveKit | WebRTC (UDP, TURN/TLS fallback) | Token from `POST /sessions`; publishes camera track named `sign-cam` |
| LiveKit to Worker | WebRTC; worker joins as an agent participant | Worker subscribes only to `sign-cam` |
| Worker to Browser | LiveKit data channel, reliable, topic `ishara` | JSON messages defined in `api-contract.md` |
| API to providers | HTTPS with keys from env | Timeout on every call; errors mapped to contract codes |

---

## Request Flows

### A. Start a conversation
1. User opens the app, picks a context (`GET /api/v1/contexts`) and the hearing person's output language.
2. Browser calls `POST /api/v1/sessions {context, output_lang}`.
3. API creates LiveKit room `conv-<uuid>`, mints a participant token (TTL 30 min, publish camera, receive data) and dispatches the worker to the room.
4. API returns `{session_id, livekit_url, token, room, expires_at}`. Browser opens the camera with `frameRate: { ideal: 30 }` (never a hard `min`), tunes exposure and focus per device, measures the delivered rate after a warm-up, keeps the better of 720p and 480p, and shows the "device too slow" screen with the phrase grid only below 20 fps. Otherwise it connects and publishes `sign-cam`.
5. Worker joins, subscribes to `sign-cam`, sends `worker.ready` on the data channel. UI shows "ready to sign".

### B. Deaf to hearing (video in, text + speech out)
Turn-based on one phone screen: the deaf person presses **Record**, signs, presses **Stop**, confirms the recognised signs, and the screen then switches to the staff member, who reads, listens and replies; after the reply the screen switches back and plays it as sign clips. The front end only accepts `signing.*` and `recognition.*` messages while Record is on (it sends `control.reset` when Record is pressed), so hand movements outside a recording are never read as a message. Several segments signed during one recording are merged into one message. At the start of each conversation, before the record button is available, the front end shows a notice asking for one sign at a time with a short pause after each (an animated sign, pause, sign, pause strip, readable without text) that the person closes with OK, and keeps a small version on screen while recording. **AI:** the recogniser can rely on these pauses to cut signs; tell the front end the pause length the model needs so the notice can match it. *Possible contract addition for AI/back end:* explicit `control.record_start` / `control.record_stop` messages so the worker can close a segment on Stop instead of waiting for hands down.
1. Worker reads frames (`rtc.VideoStream`) and runs `ishara.features` per frame: pose 33, hands 2x21, face subset, normalised exactly as in training.
2. Segmenter watches hand height and motion. Hands rise: emits `signing.started`. Hands drop or stay still about 1.5 s: emits `signing.ended` and closes the segment (max 1024 frames, about 34 s).
3. Recogniser runs on the segment (sliding-window classifier, isolated model + DTW, or CTC, as the model manifest selects) and emits `recognition.final` with the recognition JSON. Optional `recognition.partial` during signing.
4. Browser shows chips with top-3 alternatives. The deaf person confirms or taps an alternative.
5. Browser calls `POST /translate {recognition, context, targets}`. API sends the confirmed glosses to the LLM with the translation rules, validates the JSON reply, returns `{darija, arabic, french, uncertain}`.
6. Browser shows the text in large type on the hearing side, then calls `POST /tts {text, lang}` and plays the audio. Text appears before audio.
7. Nothing from steps 1 to 6 is stored. Frames are dropped after feature extraction.

Latency budget (end of signing to voice): recognition under 1 s, LLM 0.5 to 1.5 s, TTS first audio 0.3 to 0.6 s. Target under 3 s.

### C. Hearing to deaf (speech in, signs + words out)
1. Hearing person holds the mic button; browser records audio (webm/opus, max 30 s).
2. Browser calls `POST /asr` (multipart `audio`, `lang` = `ar-MA` or `fr-FR`). API calls Azure AI Speech and returns `{text, lang, confidence}`. Transcript shown immediately on both halves.
3. Browser calls `POST /gloss {text, lang, context}`. API asks the LLM to express the meaning in MoSL order using only glosses from `vocab.json`, validates every gloss, and sends unknown words to `fingerspell` or leaves them as text.
4. API returns the clip list with absolute Blob URLs. Browser plays clips back to back with the written words under them; replay and 0.75x speed available.
Target: first clip playing under 2 s after the mic button is released.

### D. Fallback
The phrase grid (`GET /phrases/{context}`) is cached by the PWA service worker and works offline. Tapping a phrase shows it in large text on the other half and plays TTS when online. Typed input replaces speech when STT fails.

---

## Data Models

No database. All state is per conversation and in memory.

| Store | Holds | Lifetime |
|---|---|---|
| LiveKit room | Participants, tracks | Ends with the conversation or when the token expires (30 min) |
| Worker memory | Rolling feature buffer for the current segment | Cleared after each segment |
| Browser state | Confirmed signs, last translation, chosen context | Tab lifetime; never persisted |
| Azure Blob `clips/` | One MP4 per gloss, `<gloss_id>.mp4`, from the MSL dataset | Static |
| Azure Blob `models/` | `recogniser-<version>.onnx`, `vocab.json`, `manifest.json` | Versioned; worker loads `MODEL_VERSION` |
| Repo `backend/app/data/` | `contexts.json`, `phrases/<context>.json` | In git |

---

## Recognition Pipeline (`ai/` + `worker/`)

```
frame (RGB, 30fps)
  -> keypoints: pose 33 + left hand 21 + right hand 21 + face subset (ishara.features.FACE_POINTS)
  -> normalise: centre on shoulder midpoint (pose 11, 12), divide by shoulder width; missing hand = zeros
  -> per-frame features: positions + velocities (size = ishara.features.FEATURE_DIM)
  -> segmenter -> segment tensor [T x FEATURE_DIM]
  -> recogniser:
       sliding-window classifier with a "no sign" class
       isolated model A (64 frames, Conv1D + Transformer) with DTW nearest-neighbour fallback
       CTC model B (up to 1024 frames; vocab 0 = blank, 1 = <fs>, 2+ = signs)
  -> decode -> recognition JSON (signs, timing, confidence, top-3, removed, pauses)
```

- Training data and the server pass through the same `ishara.features` code. The MSL dataset's own .npy keypoints are not used directly: they lack face points and come from a different extractor. Features are re-extracted from the source videos.
- Models export to ONNX with fixed input shapes, plus `vocab.json` and `manifest.json` (model type, input shape, feature version, held-out metrics). The worker refuses a model whose feature version differs from the installed `ishara` package.

---

## Deployment

| Component | Target | Deployed from |
|---|---|---|
| Front end | Azure Static Web Apps (static export) | `dev` -> preview environment, `main` -> production |
| API | Azure Container Apps, image from GitHub Container Registry | `dev` -> `ishara-api-dev`, `main` -> `ishara-api` |
| Worker | Docker image; GPU host chosen by Fatih (candidates: Azure Container Apps serverless GPU, Modal, RunPod). CPU locally until then | Same tags as the API |
| LiveKit | LiveKit Cloud, one project per environment | Manual config |
| Clips, models | Azure Blob Storage | Uploaded by `ai/` scripts; never by CI on pull requests |

---

## Security Layers

| Layer | Defence |
|---|---|
| Browser | No secrets; CSP limited to API and LiveKit origins |
| API | Pydantic validation, size limits, rate limits, CORS allowlist, contract error format, provider timeouts |
| LiveKit | Short-lived per-room tokens with minimum grants, minted only by the API |
| Worker | Subscribes to one track; bounded buffers; no disk writes |
| LLM | Untrusted text delimited; JSON schema and vocabulary validation of outputs |
| Data | Nothing stored or logged beyond ids, timings and error codes |

Full requirements in `security.md`.

---

## Change Log
- 2026-11-28 00:50 UTC | Camera start: ideal 30 fps + measured check instead of hard min | Fatih review
- 2026-11-28 00:30 UTC | Initial architecture seeded from team brief (server-side recognition via LiveKit, Azure hosting) | Fatih
- 2026-11-28 02:45 UTC | Front end: turn-based Record/Stop flow, camera floor 20 fps measured, public place context | Zakaria
- 2026-11-28 UTC | Front end: sign-pause rhythm notice at the start of each conversation (OK to continue), reminder while recording | Zakaria
