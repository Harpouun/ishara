# Ishara: Architecture Reference

> Source of truth for system architecture. Update this when the architecture changes.
> Claude Code: read the relevant sections before modifying routes, the worker, LiveKit logic, features or deployment.
> Seeded from the team brief before any code existed. As code lands, replace intent with fact and keep the change log current.

---

## System Overview

```
 +--------------------------------------------------------------------------+
 | Browser PWA  (Next.js static export, nginx on Azure Container Apps)      |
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
    |    |    |    |                 | Container Apps, CPU; GPU TBD       |
    |    |    |    |                 | ishara.features -> segmenter ->    |
    |    |    |    |                 | recogniser (ONNX Runtime)          |
    |    |    |    |                 +------------------------------------+
    v    v    v    v
 Claude     ElevenLabs   Azure AI Speech    Azure Blob Storage
 Haiku 5.5  (TTS)        (STT ar-MA/fr-FR)  (sign clips, model artifacts)
```

| Hop | Transport | Notes |
|---|---|---|
| Browser to API | HTTPS, JSON, `/api/v1` | CORS allowlist: the front-end origins only |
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
1. Worker reads frames (`rtc.VideoStream`) and runs `ishara.features` per frame: pose 0..24, face subset (27), hands 2x21 (94 landmarks), normalised exactly as in training.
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
       metadata, then pose 0..24 + face subset (27) + left hand 21 + right hand 21, y rescaled as if the frame
       were 16:9 (feature version 2, ADR-016), so portrait and landscape phones give the same body proportions
  -> ishara.segment.PauseSegmenter: wrist above the rest line = signing;
       0.25 s hands down closes one sign, 1.5 s closes the message (contract segment); durations measured on
       frame timestamps, so any frame rate from 20 fps up behaves the same
  -> per sign: ishara.features.model_input -> [64 x FEATURE_DIM (716)] + mask
       (centred on the shoulder midpoint, scaled by shoulder width, hands also wrist-centred,
        missing hand = zeros + flag, positions + velocities; long signs resampled to 64 frames)
  -> recogniser-<version>.onnx: encoder -> 256-d embedding -> cosine to each sign's reference clips (MSL clips plus
       KArSL clips, ishara.data.karsl, and clips enrolled from recordings, ishara.data.references; ADR-017)
  -> ishara.recognise: rejected as removed no_sign when a hand is seen in under 10% of the sign's frames or the
       best cosine is below the manifest's score_floor (the softmax only compares the vocabulary's signs, so it cannot say
       "none of them"); otherwise softmax (T=0.1) -> confidence, top-3 alternatives, uncertain below the threshold
  -> recognition.partial after each sign, recognition.final after the message (contract recognition JSON)
```

- Training data and the server pass through the same `ishara.features` code. The MSL dataset's own .npy keypoints are not used directly: they lack face points and come from a different extractor. Features are re-extracted from the source videos.
- Models export to ONNX with fixed input shapes, plus `vocab.json` (API shape: 0 blank, 1 false start, signs from 2) and `manifest.json` (model type, input shape, feature version, confidence threshold, score floor, held-out metrics, credits). `ishara.recognise.Recogniser` refuses a model whose feature version or feature size differs from the installed `ishara` package. See ADR-011.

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
        ishara HolisticExtractor(rgb, ts_ms, rotation_deg) turns the frame upright and corrects for its shape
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

Everything runs in resource group `ishara-rg`, region `spaincentral` (ADR-014). `infra/azure/provision.sh` creates it.

| Component | Target | Deployed from |
|---|---|---|
| Front end | Container App `ishara-web-dev` / `ishara-web-prod`: static export served by nginx (`infra/web/`) | `deploy` workflow: `dev` to dev, `main` to prod |
| API | Container App `ishara-api-dev` / `ishara-api-prod` (`backend/Dockerfile`) | Same workflow |
| Images | Azure Container Registry `isharaacr<suffix>`, built with Docker on the Actions runner without attestations (ACR Tasks are not permitted on Azure for Students), pulled with the pull-only token `ishara-apps`, whose scope map `ishara-pull` reads `ishara-api`, `ishara-web` and `ishara-worker` (the Express environment rejects identity pulls) | Tagged with the commit SHA |
| Worker | Container App `ishara-worker-dev` / `ishara-worker-prod` from `worker/Dockerfile` (python:3.11-slim, CPU onnxruntime, non-root, `python -m worker start`, health check on 8081), built from the repo root, `DEVICE=cpu`: no ingress, it dials out to LiveKit Cloud; 2 vCPU and 4 GiB for MediaPipe and ONNX at 30 fps; one replica always running, also the maximum (no HTTP scale rule without ingress). A GPU host stays the lead's call (ADR-002) | Same workflow |
| LiveKit | LiveKit Cloud, one project per environment | Manual config |
| Clips, models | Storage `isharastore<suffix>`: `clips/<gloss_id>.mp4`, `models/<version>/vocab.json` (public read) | `python -m ishara.deploy` by the AI lead; never by CI on pull requests |
| Speech | Cognitive Services `ishara-speech` (F0) in `germanywestcentral`: Speech is not offered in Spain Central | Key stored as Container Apps secret `azure-speech-key` |

**Pipeline** (`.github/workflows/`):
- `ci` runs on every pull request and push: files under 5 MB, `contracts/validate.py`, back-end and front-end checks. It is the required status check.
- `deploy` runs only after `ci` succeeds on a push to `dev` or `main`. It builds the API, front-end and worker images with Docker, pushes them to the registry, rolls the apps to the new revision and checks `/api/v1/health`. Pull requests never get Azure credentials.
- `release-model` (manual) points an API environment at `models/<version>/` by setting `MODEL_VERSION` and `VOCAB_URL`, then waits for `/health` to report the version. No code change or rebuild.

Provider keys live only as Container Apps secrets. `dev` may mock providers that have no key yet (`MOCK_PROVIDERS`); `prod` refuses to start with any mock.

**Configuration** (`infra/azure/configure.sh`, run by hand after `provision.sh` whenever keys or the model change): `STAGE=dev|prod` plus the provider values as environment variables (`CLAUDE_DOCS/env-vars.md`). It validates everything before any write (`wss://` LiveKit URL, voice ids, `MODEL_VERSION` format, `models/<version>/vocab.json` reachable and holding signs, optionally the ElevenLabs key), stores keys as Container Apps secrets, sets the API's variables with `secretref:`, sets `MOCK_PROVIDERS` on dev from what is still missing and removes it on prod (refused unless every provider and the model are given), configures `ishara-worker-<stage>` (same LiveKit secrets and agent name, `MODEL_BASE_URL`, `MODEL_VERSION`, `DEVICE=cpu`, after checking the worker's model files are uploaded) and says what the worker still lacks to start, then waits for `/health` to report the model version and prints which providers are real. `DRY_RUN=1` prints the planned writes with secrets masked.

---

## API implementation (`backend/`)

As built in `feat/be-api`.

```
app/main.py          app factory: middleware, CORS, error handlers, routers under /api/v1
app/config.py        Settings (env) and every limit, timeout and policy constant
app/middleware.py    request ids, content-free access log, security headers, body caps, last-resort 500
app/errors.py        contract error format; one handler per failure kind
app/ratelimit.py     slowapi limits keyed on client IP (TRUSTED_PROXY_HOPS)
app/multipart.py     in-memory multipart parser for /asr (audio is never spooled to disk)
app/routers/         catalog (health, contexts, phrases), conversation (sessions, translate, gloss), speech (asr, tts)
app/schemas/         Pydantic models mirroring contracts/openapi.json
app/services/        livekit, llm, translation, glossing, stt, tts, vocab, prompts, catalog, mock, container
app/data/            contexts.json, phrases/<context>.json
```

- **Providers** sit behind `SessionProvider`, `LLMProvider`, `Translator`, `Glosser`, `STTProvider` and `TTSProvider`. `services/container.py` builds the real set or the mock set once at startup and closes the clients on shutdown.
- **Mock mode** (`APP_ENV` local or dev, never prod; `MOCK_PROVIDERS=1`, or a list such as `livekit,llm,tts` to mock only some providers) answers from `contracts/examples.json`. `/tts` returns a short silent MP3 and `/sessions` refreshes `expires_at`. Contexts and phrases always come from `app/data/`. Request validation runs in both modes.
- **Startup** fetches `vocab.json` from `VOCAB_URL` and fails if it cannot. Expected shape: a JSON array of `{"index", "gloss_id", "gloss"}` with indices `0..n-1` in order. Entries 0 and 1 (blank, false start) are never valid output.
- **`/sessions`** creates room `conv-<uuid4>` (at most 2 participants, the counter device and the worker; empty timeout 300 s). It dispatches `LIVEKIT_AGENT_NAME` with metadata `{"context"}`, then mints the browser token: TTL 30 min, join that room only, publish camera and microphone, publish data, no subscribe, no admin, list, create or record grants. If dispatch fails the room is deleted and the client gets `LIVEKIT_FAILED`.
- **LLM requests** (`services/llm.py`). The system prompt is `app/prompts/<name>.md` and holds no request data. The first user turn starts with an optional trusted reference block (the vocabulary for `/gloss`, prompt-cached), followed by the request data in tags:
  - `/translate`: `<context>pharmacy</context>` and `<signs>[{"position","gloss_id","gloss","uncertain"}]</signs>`. Gloss labels come from `vocab.json`, never from the request, and every `gloss_id` must be in the vocabulary.
  - `/gloss`: `<vocabulary>[{"gloss_id","gloss"}]</vocabulary>`, then `<context>`, `<language>` and `<transcript>`. `<` and `>` in the transcript are replaced so it cannot close its tag.
  - Output is constrained by a JSON schema, parsed with Pydantic and checked against the rules in `security.md`. `/gloss` also rejects `fingerspell` and `unknown` entries that do not appear in the transcript. On any failure the model's answer and a `<rejection>` reason are appended and the model is asked once more, then `LLM_FAILED`. All attempts share one budget (`LLM_BUDGET_S`, 12 s); each attempt is capped at the smaller of `LLM_TIMEOUT_S` and the time left, and no retry starts with under 2 s left, so the API always answers before the front end's 14 s timeout. A missing prompt file is `LLM_FAILED`, logged as `prompt_missing`.
- **`/asr`** uses Azure AI Speech fast transcription, which accepts webm/opus (ADR-009). The format is sniffed from the bytes. Audio over 30 s, judged by the duration Azure reports, is `PAYLOAD_TOO_LARGE`. Confidence is the duration-weighted mean over phrases.
- **`/tts`** streams ElevenLabs MP3. Provider errors are detected before the first byte, so they are always `TTS_FAILED`; a stream cut midway is logged and the UI keeps the text.
- **Logs** are JSON with an allowlist of fields (request id, route template, status, latency, error code and reason). Uvicorn's access log is disabled because it prints raw paths.
- **Image**: `docker build -f backend/Dockerfile .` from the repo root. Python 3.11 slim, non-root user, dependencies pinned in `backend/requirements.lock`.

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
- 2026-11-29 08:00 UTC | Docs match the code: front end on nginx Container Apps, 94 landmarks (pose 25), vocabulary-size wording | Fatih (fix/docs-pitch-consistency)
- 2026-11-28 23:30 UTC | Reference sources: MSL, KArSL, enrolled recordings; vocab-v2 | Fatih (feat/ai-enrolled-references)
- 2026-11-28 22:30 UTC | Reference clips can be enrolled from recordings; vocab-v2 (24 signs) | Fatih (feat/ai-enrolled-references)
- 2026-11-28 21:00 UTC | Feature version 2: HolisticExtractor corrects landmarks for the frame's shape; the segmenter's aspect argument (17:30 entry) is removed because its input is already corrected | Fatih (fix/ai-portrait-aspect)
- 2026-11-28 19:30 UTC | Recogniser rejects movements that match no vocabulary sign (no hands, or best cosine below score_floor) as removed no_sign | Fatih (fix/ai-open-set-rejection, after Haroun's end-to-end findings)
- 2026-11-28 17:30 UTC | Pause segmenter places its rest line using the upright frame's aspect: on portrait phones hands never counted as down, so signs were cut every 5 s and messages only at 1024 frames | Haroun (fix/ai-rest-line-aspect), for Fatih's review
- 2026-11-28 16:55 UTC | Worker image installs EGL and GLES (MediaPipe's tasks library needs them on CPU) and the build fails if MediaPipe's native library cannot load | Haroun (fix/wk-mediapipe-libs)
- 2026-11-28 16:17 UTC | Deployment: worker runs as Container App `ishara-worker-<stage>` on CPU (no ingress), built and rolled by the deploy workflow, configured by configure.sh | Haroun (feat/infra-configure)
- 2026-11-28 16:12 UTC | Worker adapted to the timed segmenter and upright frames: capture-time clock, frame rotation passed to ishara, worker no longer subsamples frames | Haroun (feat/wk-plumbing)
- 2026-11-28 15:10 UTC | Images pulled with a pull-only ACR token; deploy-app.sh handles an app's first switch to the registry | Haroun (fix/ci-registry-token)
- 2026-11-28 15:10 UTC | Segmenter thresholds in seconds; frames turned upright before detection | Fatih (feat/ai-recogniser, worker questions from Haroun)
- 2026-11-28 14:50 UTC | Worker as built: start-up model checks, sign-cam subscription, threaded pipeline with bounded queues, ordered data-channel output, Docker image | Haroun (feat/wk-plumbing)
- 2026-11-28 14:30 UTC | Deployment: configure.sh turns provider keys and the model version into a configured environment | Haroun (feat/infra-configure)
- 2026-11-28 13:46 UTC | Front end: sign-pause rhythm notice at the start of each conversation (OK to continue), reminder while recording | Zakaria
- 2026-11-28 13:45 UTC | Blob layout for model folders and clips; deploy script | Fatih (feat/ai-recogniser)
- 2026-11-28 13:30 UTC | Recognition pipeline replaced with the implemented one: pause segmenter + embedding recogniser with prototypes (ADR-011) | Fatih (feat/ai-recogniser)
- 2026-11-28 05:30 UTC | Deployment section rewritten for Container Apps in Spain Central, ACR and the three workflows | Haroun (feat/be-api)
- 2026-11-28 04:00 UTC | Mock mode can be enabled per provider | Haroun (feat/be-api)
- 2026-11-28 03:05 UTC | LLM calls run inside one overall time budget | Haroun (feat/be-api)
- 2026-11-28 02:45 UTC | Front end: turn-based Record/Stop flow, camera floor 20 fps measured, public place context | Zakaria
- 2026-11-28 02:10 UTC | Added the API implementation section (modules, mock mode, vocab.json shape, LiveKit room and grant policy, LLM request format, ASR and TTS behaviour) | Haroun (feat/be-api)
- 2026-11-28 00:50 UTC | Camera start: ideal 30 fps + measured check instead of hard min | Fatih review
- 2026-11-28 00:30 UTC | Initial architecture seeded from team brief (server-side recognition via LiveKit, Azure hosting) | Fatih
