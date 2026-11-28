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
4. API returns `{session_id, livekit_url, token, room, expires_at}`. Browser opens the camera with `frameRate: { ideal: 30 }` (never a hard `min`, which makes the camera fail outright on weak phones), checks the delivered rate, retries at 640x480 if it is under 30, and shows the "device too slow" screen with the phrase grid if it still is. Otherwise it connects and publishes `sign-cam`.
5. Worker joins, subscribes to `sign-cam`, sends `worker.ready` on the data channel. UI shows "ready to sign".

### B. Deaf to hearing (video in, text + speech out)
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
| Azure Blob `clips/` | One MP4 per gloss, `<gloss_id>.mp4`, from the MSL dataset (`python -m ishara.data.clips`: at most 480p, H.264, 25 fps, no audio) | Static |
| Azure Blob `models/` | `<version>/recogniser-<version>.onnx`, `vocab.json`, `manifest.json`, `holistic_landmarker.task` | Versioned prefix; worker and API load `MODEL_VERSION` |
| Repo `backend/app/data/` | `contexts.json`, `phrases/<context>.json` | In git |

---

## Recognition Pipeline (`ai/` + `worker/`)

```
frame (RGB, 30fps)
  -> ishara.features.extract.HolisticExtractor(rgb, ts_ms, rotation_deg): frame turned upright from its rotation
       metadata, then pose 0..24 + face subset (27) + left hand 21 + right hand 21
  -> ishara.segment.PauseSegmenter: wrist above the rest line = signing;
       0.25 s hands down closes one sign, 1.5 s closes the message (contract segment); durations measured on
       frame timestamps, so any frame rate from 20 fps up behaves the same
  -> per sign: ishara.features.model_input -> [64 x FEATURE_DIM (716)] + mask
       (centred on the shoulder midpoint, scaled by shoulder width, hands also wrist-centred,
        missing hand = zeros + flag, positions + velocities; long signs resampled to 64 frames)
  -> recogniser-<version>.onnx: encoder -> 256-d embedding -> cosine to each sign's MSL reference clips
  -> ishara.recognise: softmax (T=0.1) -> confidence, top-3 alternatives, uncertain below the manifest threshold
  -> recognition.partial after each sign, recognition.final after the message (contract recognition JSON)
```

- Training data and the server pass through the same `ishara.features` code. The MSL dataset's own .npy keypoints are not used directly: they lack face points and come from a different extractor. Features are re-extracted from the source videos.
- Models export to ONNX with fixed input shapes, plus `vocab.json` (API shape: 0 blank, 1 false start, signs from 2) and `manifest.json` (model type, input shape, feature version, confidence threshold, held-out metrics, credits). `ishara.recognise.Recogniser` refuses a model whose feature version or feature size differs from the installed `ishara` package. See ADR-011.

### Worker as built (`worker/`)

```
python -m worker dev|start   (worker/__main__.py)
  config.Settings from env -> models.model_artifacts:
     download manifest.json, check model_version + feature_version against ishara  (else exit MODEL_LOAD_FAILED)
     download vocab.json, recogniser-<v>.onnx, holistic_landmarker.task (sha256 from the manifest)
     load ishara.recognise.Recogniser once as a check, then register with LiveKit as LIVEKIT_AGENT_NAME
  job process prewarm: Recogniser + recognition thread pool (2 threads)
  per dispatched room (agent.RoomSession):
     dispatch metadata {"context"} validated; connect with auto-subscribe off
     worker.ready to every participant as it joins
     subscribe only to the first video track named sign-cam; a re-published sign-cam (camera retry) is picked up again
     rtc.VideoStream(RGB24, ring buffer of 2) -> pipeline.SignPipeline.offer(rgb, capture time, rotation)
        (drops the oldest frame when full; pixels passed on as received, never rotated or resized here)
  pipeline.SignPipeline (one per sign-cam stream):
     one extraction thread per stream (MediaPipe VIDEO mode is stateful):
        ishara HolisticExtractor(rgb, ts_ms, rotation_deg) turns the frame upright
        -> ishara PauseSegmenter (durations in seconds; 1024-frame cap per message lives there)
     each Sign -> Recogniser.recognise_sign on the shared pool
     one ordered result loop: signing.started, recognition.partial per sign, signing.ended, recognition.final
     every Recognition validated against the contract model before it is sent; topic ishara, reliable
     effective fps over 2 s < MIN_FPS -> quality.warning low_fps (throttled to one per 10 s)
     extraction or recognition failure -> error PIPELINE_FAILED, segment discarded, stream continues
  browser data: only v=1 control.* passes validation (control.reset discards the segment, control.context updates
  the session context); anything else is dropped and logged by type only
```

- Timestamps (`t`, segmenter time) are seconds since the worker joined the room, taken from each frame's capture timestamp (`pipeline.CaptureClock`: anchored to the receive clock on the first frame, and again when a restarted track's timestamps go backwards, so time never moves back). The segmenter's thresholds are durations, so measuring them on capture time keeps network jitter from splitting or merging signs. MediaPipe gets strictly increasing milliseconds derived from them.
- Rotation comes from `VideoFrameEvent.rotation` (0, 90, 180, 270) and is applied only inside `ishara.features`, so training and serving share one preprocessing path.
- Logs carry room, segment id, timings, model version, dropped-frame counts and exception types. Never glosses, keypoints or exception messages (validation errors quote their input).
- The context is held per session but not used by the recogniser: the vocabulary is the same for every context today.

---

## Deployment

| Component | Target | Deployed from |
|---|---|---|
| Front end | Azure Static Web Apps (static export) | `dev` -> preview environment, `main` -> production |
| API | Azure Container Apps, image from GitHub Container Registry | `dev` -> `ishara-api-dev`, `main` -> `ishara-api` |
| Worker | Docker image `worker/Dockerfile` (python:3.11-slim, CPU onnxruntime, non-root, `python -m worker start`, health check on 8081), built from the repo root. GPU host chosen by Fatih (candidates: Azure Container Apps serverless GPU, Modal, RunPod); the CPU image runs anywhere until then | Same tags as the API |
| LiveKit | LiveKit Cloud, one project per environment | Manual config |
| Clips, models | Azure Blob Storage | `python -m ishara.deploy` by the AI lead; never by CI on pull requests |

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
- 2026-11-28 16:12 UTC | Worker adapted to the timed segmenter and upright frames: capture-time clock, frame rotation passed to ishara, worker no longer subsamples frames | Haroun (feat/wk-plumbing)
- 2026-11-28 15:10 UTC | Segmenter thresholds in seconds; frames turned upright before detection | Fatih (feat/ai-recogniser, worker questions from Haroun)
- 2026-11-28 14:50 UTC | Worker as built: start-up model checks, sign-cam subscription, threaded pipeline with bounded queues, ordered data-channel output, Docker image | Haroun (feat/wk-plumbing)
- 2026-11-28 13:45 UTC | Blob layout for model folders and clips; deploy script | Fatih (feat/ai-recogniser)
- 2026-11-28 13:30 UTC | Recognition pipeline replaced with the implemented one: pause segmenter + embedding recogniser with prototypes (ADR-011) | Fatih (feat/ai-recogniser)
- 2026-11-28 00:50 UTC | Camera start: ideal 30 fps + measured check instead of hard min | Fatih review
- 2026-11-28 00:30 UTC | Initial architecture seeded from team brief (server-side recognition via LiveKit, Azure hosting) | Fatih
