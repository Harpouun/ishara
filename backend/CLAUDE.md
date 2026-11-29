# backend/CLAUDE.md: Ishara API

> Adds to the root `CLAUDE.md`; never overrides it. Owner: **Haroun**. Prompts in `app/prompts/` are owned by **Fatih**.

## What this service is

The FastAPI app that holds every third-party key. It creates LiveKit rooms and tokens, transcribes speech (Azure AI Speech), turns signs into sentences and sentences into sign lists (LLM), and synthesises voice (ElevenLabs). It never sees video and never stores anything.

## Stack

Python 3.11, FastAPI, Pydantic v2 + pydantic-settings, Uvicorn, httpx (async), `livekit-api`, Anthropic SDK, Azure Speech SDK or REST, slowapi (rate limits), pytest + respx. Docker image deployed to Azure Container Apps.

## Rules

- **Contract first.** `contracts/openapi.json` is the source of truth; the front end generates types from it, not from FastAPI. Implement it exactly: Pydantic models mirror its schemas (same field names, enums, limits), routes use the same paths and status codes. Add a contract test that validates every response your tests produce against the matching schema in `contracts/openapi.json` (reuse the `jsonschema` approach in `contracts/validate.py`), so drift fails CI.
- One error format via a global exception handler. Map provider failures to contract codes; never leak provider messages or stack traces.
- Every outbound call has a timeout (LLM 10 s, STT 15 s, TTS 10 s) and runs async.
- Providers sit behind small interfaces (`LLMProvider`, `STTProvider`, `TTSProvider`) in `app/services/`, so swapping Haiku for another model is a config change.
- LLM request and response formats, validation rules and the prompt handoff: `CLAUDE_DOCS/llm-integration.md`.
- LLM calls: system prompt from `app/prompts/<name>_v<N>.md`, untrusted text delimited in the user turn, no sampling parameters, JSON output constrained by a schema (ADR-010) and validated with Pydantic, plus the vocabulary and number checks in `security.md`. One retry, then `LLM_FAILED`.
- Never log bodies, transcripts, glosses or translations. Log request id, route, status, latency, error code.
- Config only through `app/config.py` (pydantic-settings). Every new variable goes into `.env.example` and `CLAUDE_DOCS/env-vars.md`.
- Ship a mock mode (`APP_ENV=local` + `MOCK_PROVIDERS=1`) returning the matching `*.response` entries from `contracts/examples.json`, so the front end never waits on real providers. Ship this mock first (target: Sat 03:00).

## Structure (target)

```
app/main.py            app factory, CORS, middleware, routers
app/config.py          settings, rate limits, timeouts
app/routers/           health, contexts, sessions, translate, tts, asr, gloss, phrases
app/schemas/           Pydantic models mirroring the contract
app/services/          livekit, llm, stt, tts providers
app/prompts/           translate_v2.md, gloss_v1.md (Fatih)
app/data/              contexts.json, phrases/<context>.json
tests/                 one test file per router: happy path + at least one failure
```

## Verify

`ruff check . && ruff format --check . && pytest`. For route changes also hit the endpoint through `/docs` locally and confirm the contract test passes; after editing `contracts/`, run `python contracts/validate.py`.
