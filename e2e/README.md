# End-to-end checks against a deployed environment

Run after every deploy. Both scripts talk to the live apps exactly as a user's phone does, print a
pass/fail table with timings, and exit non-zero on any failure. An app that is down or still serves
the placeholder image is reported as such within about 20 seconds (exit code 2).

| Script | Covers |
|---|---|
| `make_audio.py` | Generates the test speech with Azure Speech text to speech (fr-FR Denise, ar-MA Mouna) into `e2e/.out/`. Never committed |
| `api_check.py` | `/health`; `/contexts` (all 6); `/phrases` for every context; CORS preflight (web origin allowed, `https://evil.example` refused); `/sessions` (201, says whether the token is a real LiveKit JWT or the mock example); `/translate`, `/gloss` with the contract examples; `/tts` returns MP3; `/asr` with real speech in fr-FR and ar-MA; error paths 404 `UNKNOWN_CONTEXT`, 413 oversize audio, 415 MP3, 422 bad body. Every JSON body is validated against `contracts/openapi.json`; every error must carry `request_id` equal to its `X-Request-ID` header |
| `browser_check.mjs` | Chromium on a mid-range Android profile with a fake camera and a fake microphone playing the French test speech: security headers (CSP, Permissions-Policy, nosniff), start screen, pharmacy, conversation screen, phrase grid, a phrase reaching the staff side, the staff mic reply going through real Azure speech to text, and that reply reaching the deaf side. Also fails on any console error or CSP violation. Screenshots of every step go to `e2e/.out/screens/` |

## Prerequisites

- Python 3.11+ with `pip install httpx jsonschema`
- Node 22 with Playwright and Chromium: `npm i -g playwright && npx playwright install chromium`
- Azure CLI logged in to the Ishara subscription (only `make_audio.py` needs it, to read the Speech key),
  or the key in `AZURE_SPEECH_KEY`. The key stays in memory and is never printed

## Run

From the repo root. Use `-prod` instead of `-dev` in both URLs for production.

```bash
python e2e/make_audio.py
python e2e/api_check.py \
  --api https://ishara-api-dev.yellowocean-964a6e1b.spaincentral.azurecontainerapps.io \
  --web https://ishara-web-dev.yellowocean-964a6e1b.spaincentral.azurecontainerapps.io
node e2e/browser_check.mjs \
  --web https://ishara-web-dev.yellowocean-964a6e1b.spaincentral.azurecontainerapps.io
```

Add `--headed` to `browser_check.mjs` to watch the browser. Each run creates one LiveKit room and
sends three clips to real speech to text, well under the API rate limits.
