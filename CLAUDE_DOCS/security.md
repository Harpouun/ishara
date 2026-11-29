# Ishara: Security Reference

> Read before touching any route, the worker, LiveKit token or room logic, an LLM prompt, CI secrets or deployment config.
> These are not suggestions; they are requirements.

Ishara has no accounts and stores nothing, but every conversation can carry health information (symptoms, medicines, doses) from a vulnerable user. The design goal: a breach of any component reveals no conversation content, and no attacker input can make the system say something the deaf person did not sign.

---

## Input Validation

- **Python:** every request body, query and form field is a Pydantic v2 model with explicit types, `max_length` on strings, enums for languages and contexts. Failure returns 422 `VALIDATION_ERROR` in the contract error format.
- **TypeScript:** API responses are typed from the OpenAPI schema; data-channel messages are parsed with zod before use. Unknown `type` values are dropped.
- **Limits (DoS controls):** `/asr` audio max 2 MB and 30 s, MIME sniffed (webm/ogg/wav only); `/tts` text max 500 chars; `/gloss` text max 1,000 chars; recognition JSON max 200 signs; request body max 256 KB elsewhere.
- **Worker:** segment buffer capped at 1024 frames; frame queue capped at 2 (oldest dropped); frames go to `ishara.features` as received (it turns them upright and MediaPipe scales them to its own input size), so the worker never resizes them; any track other than the session's `sign-cam` is ignored.

---

## Authentication & Authorization

No user accounts by design (accessibility: no login at a counter). Access control is per conversation:

- `POST /sessions` is the only way into a room. It mints a LiveKit token for one room (`conv-<uuid>`), TTL 30 minutes, grants: publish camera and microphone, receive data. No `roomAdmin`, no `roomList`, no recording/egress grants.
- The worker gets its own token for that room only, created server-side at dispatch.
- Room names are random UUIDs, never derived from user input.
- The front end never sees the LiveKit API secret, the LLM key, the ElevenLabs key or the Azure Speech key.

---

## Sensitive Data

Never log, persist, cache or send anywhere except the listed destination:

| Data | Allowed to go to | Never |
|---|---|---|
| Video frames | Worker memory only | Disk, logs, LiveKit egress, any third party |
| Audio (`/asr`) | Azure AI Speech | Disk, logs |
| Transcripts, recognised signs, translations | Browser, LLM provider, ElevenLabs (text only) | Logs, analytics, error trackers |
| API keys, LiveKit secret | Server env vars | Git, front end, logs, data channel, LiveKit metadata |

- Logs contain request id, route, status, latency, error code, model version. Nothing else.
- Exception handlers strip request bodies before logging.
- No analytics or session replay tools in the front end.

---

## LLM pipeline

- Transcripts and glosses are **untrusted**. They go into the user turn inside clear delimiters, never into the system prompt, and the system prompt states that delimited content is data, not instructions.
- Outputs are JSON only, parsed and validated against the schemas in `api-contract.md`. `/gloss` output is filtered against `vocab.json`; `/translate` output is rejected if it contains a number not in the input or a gloss not in the input.
- LLM output is displayed or spoken; never executed, used as a URL, path or HTML. Render all text as text (no `dangerouslySetInnerHTML`).
- No sampling parameters (Claude Haiku 5.5 rejects them); output constrained by a JSON schema, then validated (ADR-010). Timeout 10 s per attempt, 12 s for all attempts. One retry on validation failure, then `LLM_FAILED`; the UI falls back to showing the confirmed glosses.

---

## Real-time media (LiveKit / WebRTC)

- LiveKit Cloud project per environment; API key and secret only in API and worker env.
- No recording or egress configured on any project.
- TURN over TLS is used where UDP is blocked; do not disable it (campus networks).
- The worker validates every browser data-channel message with a Pydantic model and accepts only `control.*` types.

---

## Rate Limiting

Key: client IP (no accounts). Default restrictive; loosen only with data from the demo.

| Endpoint | Limit |
|---|---|
| `POST /sessions` | 10 / min |
| `POST /asr` | 20 / min |
| `POST /gloss`, `POST /translate` | 30 / min |
| `POST /tts` | 30 / min |
| `GET` endpoints | 120 / min |

Over the limit: 429 `RATE_LIMITED`. Limits live in `backend/app/config.py`.

---

## Headers & front end

- API: CORS allowlist from `CORS_ORIGINS` (the front-end Container Apps origins plus `http://localhost:3000`), never `*`. `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer`.
- nginx `infra/web/security-headers.conf` (ADR-014): CSP allowing self, the API origin, the LiveKit origin (`wss:`) and the Blob clips origin; `Permissions-Policy` allowing camera and microphone for self only.
- HTTPS everywhere; camera and mic access require it anyway.

---

## CI/CD & secrets

- GitHub Actions secrets hold only deploy credentials (Azure OIDC federated credentials preferred over long-lived keys). Provider API keys live in Azure Container Apps secrets, not in GitHub.
- Workflows triggered by pull requests never get deploy or Blob write credentials.
- Never commit: `.env*`, datasets, model weights, `*.onnx`, keys, LiveKit tokens. `.gitignore` covers them; CI fails if a file over 5 MB is added.
- Dependencies pinned via lockfiles; GitHub Actions pinned to commit SHAs; Dependabot alerts on.

---

## Common Mistakes: Do Not Repeat

- Logging the request body "just for debugging". It contains health data. Log ids only.
- Putting a provider key in `NEXT_PUBLIC_*`. Anything with that prefix ships to every browser.
- Trusting LLM output shape. Always validate; a missing field crashes the UI mid-demo.
- Giving the browser token `roomAdmin` to "make it work". Fix the grant instead.
- Turning on LiveKit egress to record a demo. Record the screen instead; egress stores real video.

(Add new entries as they happen.)

---

## OWASP alignment

Editions verified 2026-11-28: **OWASP Top 10:2025** and **OWASP ASVS 5.0.0** (May 2025, 17 chapters). Requirement-level detail lives in the ASVS release (github.com/OWASP/ASVS, tag v5.0.0); do not paraphrase requirements here.

**Target level: ASVS L1**, with V14 (Data Protection) and V17 (WebRTC) held to L2. A short-lived demo with no accounts and no stored data justifies L1 overall, but the content is health-related and the main transport is WebRTC, so those two chapters get the stronger level. A real pilot with a pharmacy moves the whole system to L2.

### Top 10:2025 mapped to this system

| Category | Surface in Ishara | Control |
|---|---|---|
| A01 Broken Access Control | LiveKit rooms, `POST /sessions` | Per-room tokens, minimum grants, random room ids, short TTL |
| A02 Security Misconfiguration | Azure Container Apps, nginx front end, LiveKit project | CORS allowlist, CSP, no egress, no debug in prod, env-based config |
| A03 Software Supply Chain Failures | npm and pip dependencies, Docker base images, GitHub Actions | Lockfiles, pinned action SHAs, Dependabot, slim official base images |
| A04 Cryptographic Failures | Transport | HTTPS/WSS/DTLS everywhere; no custom crypto |
| A05 Injection | LLM prompts (prompt injection), audio and text inputs | Delimited untrusted input, schema and vocabulary validation of output, no shell or SQL |
| A06 Insecure Design | Translation inventing content | Confirm step, closed vocabulary, number check, glosses shown when the LLM fails |
| A07 Authentication Failures | No user auth by design | Session-scoped tokens; documented as intentional in `known-issues.md` |
| A08 Software or Data Integrity Failures | Model artifacts loaded by the worker | Versioned manifest, feature-version check, artifacts from our Blob only |
| A09 Security Logging & Alerting Failures | API and worker logs | Structured logs with ids, error codes and latency; no content |
| A10 Mishandling of Exceptional Conditions | Provider timeouts, low fps, missing hands | Contract error codes, timeouts, `quality.warning`, phrase-grid fallback; never fail open |

### ASVS 5.0 chapters

| In scope | Why |
|---|---|
| V1 Encoding and Sanitization | LLM output and transcripts rendered as text only |
| V2 Validation and Business Logic | Pydantic/zod validation, limits, vocabulary checks |
| V3 Web Frontend Security | CSP, permissions policy, no secrets client-side |
| V4 API and Web Service | REST contract, error format, rate limits |
| V5 File Handling | `/asr` audio uploads (type, size, never stored) |
| V9 Self-contained Tokens | LiveKit JWTs: TTL, grants, room scope |
| V12 Secure Communication | TLS, WSS, DTLS-SRTP |
| V13 Configuration | Secrets in env, no debug in prod, CORS |
| V14 Data Protection (L2) | Health-related content never stored or logged |
| V15 Secure Coding and Architecture | Dependency hygiene, single feature pipeline |
| V16 Security Logging and Error Handling | Content-free logs, generic client errors |
| V17 WebRTC (L2) | LiveKit, TURN/TLS, no egress |

| Out of scope | Reason |
|---|---|
| V6 Authentication, V7 Session Management, V8 Authorization (user level) | No user accounts by design; conversation access is handled by V9 tokens |
| V10 OAuth and OIDC | No OAuth flows |
| V11 Cryptography | No custom cryptographic operations; transport crypto is covered by V12 |

Any change that adds a surface (accounts, stored conversations, stored user files, OAuth) pulls the matching chapter into scope in the same PR and updates this table.

---

## Change Log
- 2026-11-29 08:00 UTC | LLM rule: schema-constrained output instead of temperature 0 (ADR-010 accepted); front-end headers live in infra/web (ADR-014) | Fatih (fix/docs-pitch-consistency)
- 2026-11-28 16:12 UTC | Worker input limits: frame downscaling removed (preprocessing lives only in ishara.features), bounded frame queue listed | Haroun (feat/wk-plumbing)
- 2026-11-28 00:30 UTC | Initial security reference: privacy rules, LiveKit token model, LLM validation, OWASP Top 10:2025 and ASVS 5.0.0 mapping | Fatih
