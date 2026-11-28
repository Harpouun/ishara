# contracts/

The contract between front end, API and worker. **Contract first:** these files are written before the code, the backend implements them, the front end generates its types from them.

| File | What | Used by |
|---|---|---|
| `openapi.json` | OpenAPI 3.1: every `/api/v1` route, plus the LiveKit data-channel messages under `components.schemas` (`WorkerMessage`, `BrowserMessage`) | Front end: `npm run gen:api` (openapi-typescript). Backend: response models must match. Worker: message models must match |
| `examples.json` | One synthetic example per request, response, error and data-channel message, each naming its schema | Backend mock mode (`MOCK_PROVIDERS=1`), front end fixtures and tests |
| `validate.py` | Checks `openapi.json` is valid and every example matches its schema | CI on every PR; run locally after any contract edit |

Human-readable version and rules: `CLAUDE_DOCS/api-contract.md`.

## Change process

1. Edit `openapi.json`, `examples.json` and `CLAUDE_DOCS/api-contract.md` in one PR (`docs(contract): ...` or `feat(contract): ...`).
2. Run `python contracts/validate.py` (needs `pip install jsonschema openapi-spec-validator`).
3. Approval: Fatih plus the owner on each affected side (Haroun for API/worker, Zakaria for front end).
4. After merge: front end runs `npm run gen:api`; backend updates Pydantic models and its contract tests.
