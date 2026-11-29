# Ishara: Environment Variables

> Master list of every environment variable across all apps.
> Claude Code: update this whenever an env var is added, renamed, confirmed or removed. Each app ships a `.env.example` with the same names and no values.
> Secrets live in Azure Container Apps secrets (prod/dev) and in local `.env` files (never committed).

---

## frontend/ (build-time, public: never put secrets here)

| Name | Required | Example | Notes |
|---|---|---|---|
| `NEXT_PUBLIC_API_URL` | yes (unless mock) | `https://ishara-api-dev.<region>.azurecontainerapps.io` | API **origin only**: the contract's paths already start with `/api/v1`, so a trailing `/api/v1` here would double it. LiveKit URL comes from `POST /sessions`, not from env. A non-mock build without it shows a configuration error instead of calling anything |
| `NEXT_PUBLIC_CLIPS_BASE_URL` | yes (for clips) | `https://<account>.blob.core.windows.net/clips` | Public clip library, one `<gloss_id>.mp4` per gloss. Recognised signs are shown to the deaf person as these clips (they may not read). Same container as backend `CLIPS_BASE_URL` |
| `NEXT_PUBLIC_MOCK` | no | `1` | `1` serves `contracts/examples.json` and simulates the worker (no API or LiveKit), and shows a "demo data" badge. Never set in production |
| `NEXT_PUBLIC_APP_ENV` | no | `dev` | Environment name, `local` by default |

## backend/ (API)

| Name | Required | Secret | Notes |
|---|---|---|---|
| `APP_ENV` | yes | no | `local`, `dev`, `prod`. `/docs` is served everywhere except `prod` |
| `MOCK_PROVIDERS` | no | no | `1` mocks every provider from `contracts/examples.json`; a comma list of `livekit`, `llm`, `stt`, `tts` mocks only those and calls the others for real (e.g. `livekit,llm,tts` to test Azure Speech alone). Refused with `APP_ENV=prod` |
| `CORS_ORIGINS` | yes | no | Comma-separated exact origins; a wildcard is rejected at startup |
| `TRUSTED_PROXY_HOPS` | no | no | Proxies in front of the API that append to `X-Forwarded-For`. `1` on Azure Container Apps, `0` (default) locally. Rate limits key on the address this many hops from the right |
| `MODEL_VERSION` | no | no | Reported by `GET /health`; same value as the worker's |
| `LIVEKIT_URL` | yes | no | `wss://<project>.livekit.cloud` |
| `LIVEKIT_API_KEY` | yes | yes | |
| `LIVEKIT_API_SECRET` | yes | yes | Signs room tokens |
| `LIVEKIT_AGENT_NAME` | yes | no | Name used to dispatch the worker, must match worker |
| `LLM_PROVIDER` | yes | no | `anthropic` (default) |
| `LLM_MODEL` | yes | no | `claude-haiku-5-5` |
| `LLM_EFFORT` | no | no | `low` (default), `medium` or `high`: model effort, traded against latency |
| `LLM_TIMEOUT_S` | no | no | Per LLM attempt, default `10` |
| `LLM_BUDGET_S` | no | no | All attempts of one `/translate` or `/gloss` call together, default `12`. Must stay under the front end's 14 s request timeout |
| `ANTHROPIC_API_KEY` | yes | yes | |
| `ELEVENLABS_API_KEY` | yes | yes | |
| `ELEVENLABS_VOICE_DARIJA` | yes | no | Voice id |
| `ELEVENLABS_VOICE_ARABIC` | yes | no | Voice id |
| `ELEVENLABS_VOICE_FRENCH` | yes | no | Voice id |
| `ELEVENLABS_MODEL` | no | no | Default `eleven_multilingual_v2` |
| `AZURE_SPEECH_KEY` | yes | yes | |
| `AZURE_SPEECH_REGION` | yes | no | e.g. `westeurope` |
| `CLIPS_BASE_URL` | yes | no | Public Blob container URL for `clips/`, e.g. `https://<account>.blob.core.windows.net/clips` (printed by `python -m ishara.deploy`) |
| `VOCAB_URL` | yes | no | `vocab.json` matching the deployed model: `<MODEL_BASE_URL>/<MODEL_VERSION>/vocab.json`. Fetched once at startup; the API refuses to start without it |
| `LOG_LEVEL` | no | no | `INFO` default |
| `CONTRACTS_DIR` | no | no | Where mock mode reads `examples.json`. Defaults to the repo's `contracts/`; the Docker image sets `/srv/contracts` |

Provider variables are required only for providers that are not mocked: `livekit` needs the `LIVEKIT_*` values, `llm` needs `ANTHROPIC_API_KEY`, `CLIPS_BASE_URL` and `VOCAB_URL`, `stt` needs `AZURE_SPEECH_*`, `tts` needs the `ELEVENLABS_*` values. Startup names any that are missing.

## worker/

Read only by `worker/config.py` (pydantic-settings, also from `worker/.env`). The worker refuses to start when a required value is missing or unsafe, and prints the field names only.

| Name | Required | Secret | Notes |
|---|---|---|---|
| `LIVEKIT_URL` | yes | no | Same as backend; must start with `wss://` |
| `LIVEKIT_API_KEY` | yes | yes | |
| `LIVEKIT_API_SECRET` | yes | yes | |
| `LIVEKIT_AGENT_NAME` | yes | no | Must match backend: the worker registers for explicit dispatch under this name, so only rooms the API dispatches to get a worker. Letters, digits, `_`, `-` |
| `MODEL_BASE_URL` | yes | no | Public Blob container for `models/`, `https://` only; the worker downloads `<MODEL_BASE_URL>/<MODEL_VERSION>/{manifest.json, vocab.json, recogniser-<version>.onnx, holistic_landmarker.task}` into a temporary directory deleted on exit |
| `MODEL_VERSION` | yes | no | Current: `isolated-a-0.6` (vocab-v3, 25 signs; feature version 2; the `ishara` package refuses models built for another feature version or without `score_floor`). Same value in API and worker. Must equal the manifest's `model_version` and match `^[a-z0-9][a-z0-9._-]{0,47}$` without `..` (part of the download URL) |
| `DEVICE` | no | no | `cpu` (default, and the only option the Docker image supports) or `cuda` (needs an image with `onnxruntime-gpu`) |
| `MIN_FPS` | no | no | Default 15 (top-1 within 1 point of 25 fps down to 15 fps, `ai/reports/eval-2026-11-28.md`; phones send 17 to 25 fps). Below it (with a 5% tolerance for 29.x cameras), measured over 2 s of processed frames, the worker sends `quality.warning: low_fps` at most every 10 s |
| `LOG_LEVEL` | no | no | `INFO` default; applies to the `ishara` loggers. LiveKit's own loggers follow `LIVEKIT_LOG_LEVEL` or `--log-level` |

## ai/ (local only)

| Name | Required | Notes |
|---|---|---|
| `AI_DATA_DIR` | yes | Datasets and extracted features, outside the repo (e.g. `C:\AI\msl-data`) |
| `AI_RUNS_DIR` | no | Training outputs, outside the repo |
| `AZURE_STORAGE_CONNECTION_STRING` | for upload only | Used by `python -m ishara.deploy` (shell env only); never in CI or a file |

## CI (GitHub Actions secrets)

| Name | Notes |
|---|---|
| `AZURE_CLIENT_ID`, `AZURE_TENANT_ID`, `AZURE_SUBSCRIPTION_ID` | Secrets. OIDC federated login for deploys (identifiers, no password) |
| `AZURE_RG`, `ACR_NAME`, `STORAGE_ACCOUNT`, `ACA_DOMAIN` | Variables. Printed by `infra/azure/provision.sh` |
| `ACR_PULL_PASSWORD` | Secret. Password of the pull-only ACR token `ishara-apps`; `deploy-app.sh` stores it as each app's `acr-pull-password` secret on its first deploy |

The front end's `NEXT_PUBLIC_*` values are build arguments set by the `deploy` workflow from these variables. API settings in Azure are Container Apps environment variables; secrets are Container Apps secrets referenced with `secretref:`.

**Setting them:** `infra/azure/configure.sh` writes every API and worker variable above for one environment from the provider values given to it as environment variables, so nobody types `az` commands:

```bash
STAGE=dev LIVEKIT_URL=wss://<project>.livekit.cloud LIVEKIT_API_KEY=... LIVEKIT_API_SECRET=...   ELEVENLABS_API_KEY=... ELEVENLABS_VOICE_DARIJA=... ELEVENLABS_VOICE_ARABIC=... ELEVENLABS_VOICE_FRENCH=...   MODEL_VERSION=<version> infra/azure/configure.sh        # DRY_RUN=1 first to see the plan, secrets masked
```

Each provider group is optional on `dev`; `MOCK_PROVIDERS` is computed from what is still missing (a provider set by an earlier run stays real), and `llm` is real only once `MODEL_VERSION` points at an uploaded `vocab.json`. `prod` is refused unless LiveKit, ElevenLabs and `MODEL_VERSION` are all given. The worker (`ishara-worker-<stage>`, created by `provision.sh`) gets the same LiveKit values and agent name, `MODEL_BASE_URL=https://<storage>.blob.core.windows.net/models`, `MODEL_VERSION` and `DEVICE=cpu`; with `MODEL_VERSION` the script first checks the worker's `manifest.json`, `recogniser-<version>.onnx` and `holistic_landmarker.task` are uploaded. The worker has no mock mode, so the summary names what it still lacks to start. Keys become the Container Apps secrets `livekit-api-key`, `livekit-api-secret` and `elevenlabs-api-key`; `anthropic-api-key` and `azure-speech-key` must already exist.

---

## Change Log
- 2026-11-29 00:20 UTC | Worker MIN_FPS default 30 to 15: the low-frame-rate warning fired all the time on phones at 17 to 25 fps, where accuracy is unchanged | Haroun (fix/wk-min-fps)
- 2026-11-29 00:30 UTC | Current MODEL_VERSION isolated-a-0.6 (vocab-v3) | Fatih (feat/ai-vocab-v3)
- 2026-11-28 23:30 UTC | Current MODEL_VERSION isolated-a-0.5 (vocab-v2) | Fatih (feat/ai-enrolled-references)
- 2026-11-28 21:00 UTC | Current MODEL_VERSION isolated-a-0.4 (feature version 2) | Fatih (fix/ai-portrait-aspect)
- 2026-11-28 19:30 UTC | Current MODEL_VERSION isolated-a-0.3 | Fatih (fix/ai-open-set-rejection, after Haroun's end-to-end findings)
- 2026-11-28 16:17 UTC | Worker: configure.sh sets every worker variable on `ishara-worker-<stage>`, MODEL_VERSION rule matches worker/config.py, DEVICE optional (default cpu); ACR_PULL_PASSWORD listed | Haroun (feat/infra-configure)
- 2026-11-28 14:50 UTC | Worker table matches worker/config.py: validation rules, DEVICE optional with default cpu, MIN_FPS behaviour, LOG_LEVEL scope | Haroun (feat/wk-plumbing)
- 2026-11-28 14:45 UTC | Current MODEL_VERSION isolated-a-0.2 | Fatih (feat/ai-recogniser)
- 2026-11-28 14:30 UTC | infra/azure/configure.sh sets API and worker variables per environment | Haroun (feat/infra-configure)
- 2026-11-28 13:45 UTC | Model folder layout under `MODEL_BASE_URL`, current `MODEL_VERSION`, `VOCAB_URL` and `CLIPS_BASE_URL` values, deploy script for the storage connection string | Fatih (feat/ai-recogniser)
- 2026-11-28 05:30 UTC | CI section: OIDC secrets and deploy variables; Static Web Apps token removed (ADR-014) | Haroun (feat/be-api)
- 2026-11-28 04:00 UTC | Required variables listed per provider | Haroun (feat/be-api)
- 2026-11-28 04:00 UTC | MOCK_PROVIDERS accepts a per-provider list | Haroun (feat/be-api)
- 2026-11-28 03:30 UTC | frontend: added NEXT_PUBLIC_CLIPS_BASE_URL (recognised signs shown as clips, not words) | Zakaria
- 2026-11-28 03:05 UTC | Added LLM_TIMEOUT_S and LLM_BUDGET_S | Haroun (feat/be-api)
- 2026-11-28 02:10 UTC | Backend implemented: added MOCK_PROVIDERS, TRUSTED_PROXY_HOPS, MODEL_VERSION, LLM_EFFORT, CONTRACTS_DIR; documented startup checks | Haroun (feat/be-api)
- 2026-11-28 02:10 UTC | frontend: NEXT_PUBLIC_API_URL is the API origin only (paths carry /api/v1); added NEXT_PUBLIC_MOCK | Zakaria (front-end scaffold)
- 2026-11-28 00:30 UTC | Initial variable list from architecture | Fatih
