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
| `APP_ENV` | yes | no | `local`, `dev`, `prod` |
| `CORS_ORIGINS` | yes | no | Comma-separated exact origins |
| `LIVEKIT_URL` | yes | no | `wss://<project>.livekit.cloud` |
| `LIVEKIT_API_KEY` | yes | yes | |
| `LIVEKIT_API_SECRET` | yes | yes | Signs room tokens |
| `LIVEKIT_AGENT_NAME` | yes | no | Name used to dispatch the worker, must match worker |
| `LLM_PROVIDER` | yes | no | `anthropic` (default) |
| `LLM_MODEL` | yes | no | `claude-haiku-5-5` |
| `ANTHROPIC_API_KEY` | yes | yes | |
| `ELEVENLABS_API_KEY` | yes | yes | |
| `ELEVENLABS_VOICE_DARIJA` | yes | no | Voice id |
| `ELEVENLABS_VOICE_ARABIC` | yes | no | Voice id |
| `ELEVENLABS_VOICE_FRENCH` | yes | no | Voice id |
| `ELEVENLABS_MODEL` | no | no | Defaults in `config.py` |
| `AZURE_SPEECH_KEY` | yes | yes | |
| `AZURE_SPEECH_REGION` | yes | no | e.g. `westeurope` |
| `CLIPS_BASE_URL` | yes | no | Public Blob container URL for `clips/` |
| `VOCAB_URL` | yes | no | `vocab.json` matching the deployed model |
| `LOG_LEVEL` | no | no | `INFO` default |

## worker/

| Name | Required | Secret | Notes |
|---|---|---|---|
| `LIVEKIT_URL` | yes | no | Same as backend |
| `LIVEKIT_API_KEY` | yes | yes | |
| `LIVEKIT_API_SECRET` | yes | yes | |
| `LIVEKIT_AGENT_NAME` | yes | no | Must match backend |
| `MODEL_BASE_URL` | yes | no | Blob container for `models/` |
| `MODEL_VERSION` | yes | no | e.g. `isolated-a-0.3`; loads `recogniser-<version>.onnx`, `vocab.json`, `manifest.json` |
| `DEVICE` | yes | no | `cuda` or `cpu` |
| `MIN_FPS` | no | no | Default 30 |
| `LOG_LEVEL` | no | no | |

## ai/ (local only)

| Name | Required | Notes |
|---|---|---|
| `AI_DATA_DIR` | yes | Datasets and extracted features, outside the repo (e.g. `C:\AI\msl-data`) |
| `AI_RUNS_DIR` | no | Training outputs, outside the repo |
| `AZURE_STORAGE_CONNECTION_STRING` | for upload only | Used by export upload script; never in CI |

## CI (GitHub Actions secrets)

| Name | Notes |
|---|---|
| `AZURE_CLIENT_ID`, `AZURE_TENANT_ID`, `AZURE_SUBSCRIPTION_ID` | OIDC federated login for deploys |
| `AZURE_STATIC_WEB_APPS_API_TOKEN` | SWA deploy token |

---

## Change Log
- 2026-11-28 00:30 UTC | Initial variable list from architecture | Fatih
- 2026-11-28 02:10 UTC | frontend: NEXT_PUBLIC_API_URL is the API origin only (paths carry /api/v1); added NEXT_PUBLIC_MOCK | Zakaria (front-end scaffold)
- 2026-11-28 03:30 UTC | frontend: added NEXT_PUBLIC_CLIPS_BASE_URL (recognised signs shown as clips, not words) | Zakaria
