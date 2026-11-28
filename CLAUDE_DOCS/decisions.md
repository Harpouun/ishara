# Ishara: Architecture Decision Records

> Every meaningful technical decision (tool choice, infra change, architectural pattern) gets an entry here.
> Claude Code: add an entry when you make or are told about a decision; never delete one, mark it Superseded instead.
> Format: ID, date, decision, why, alternatives considered, status.

---

### ADR-001: Server-side recognition over LiveKit
- **Date:** 2026-11-28
- **Decision:** The phone streams camera video over WebRTC (LiveKit); a Python worker extracts keypoints and recognises signs on the server.
- **Why:** Full-quality models regardless of phone; one feature pipeline shared with training; live processing while the person signs keeps latency to about 2 to 3 s after they stop.
- **Alternatives:** In-browser MediaPipe sending keypoints only (cheaper, private by construction, but quality depends on the phone and preprocessing would need a TypeScript copy). Record-then-upload (simpler, slower).
- **Status:** Accepted

### ADR-002: Azure hosting; GPU host deferred
- **Date:** 2026-11-28
- **Decision:** Front end on Azure Static Web Apps, API on Azure Container Apps, clips and models on Azure Blob. The worker's GPU host is chosen later by the lead.
- **Why:** Team has Azure credits; one cloud for the jury story. Worker ships as a Docker image so it can run on any GPU host.
- **Alternatives:** Vercel + Render (rejected by team).
- **Status:** Accepted (GPU host: open)

### ADR-003: Public datasets only
- **Date:** 2026-11-28
- **Decision:** Train only on public datasets (MSL Maarouf et al. 2025 as main source; KArSL / Google ISLR for optional pre-training). Vocabulary = as many signs as the data supports.
- **Why:** Team decision for the weekend timeline.
- **Alternatives:** Team-recorded data (more examples per sign, rejected for now); requesting MoSL videos from the authors (dropped).
- **Status:** Accepted; risk tracked in `known-issues.md` #1

### ADR-004: Three recognisers, chosen by held-out accuracy
- **Date:** 2026-11-28
- **Decision:** Build a sliding-window classifier with a "no sign" class, an isolated-sign model with a DTW fallback, and a CTC model for continuous signing. The worker loads whichever the model manifest names.
- **Why:** Different data regimes favour different models; DTW works with very few examples; CTC handles continuous signing without timing labels.
- **Alternatives:** One model only.
- **Status:** Accepted

### ADR-005: Keypoints include face
- **Date:** 2026-11-28
- **Decision:** Pose 33 + hands 2x21 + a face subset. Exact face points defined once in `ishara.features.FACE_POINTS`.
- **Why:** Facial expressions carry MoSL grammar (questions, negation).
- **Alternatives:** Pose + hands only (75 points, matches dataset .npy).
- **Status:** Accepted

### ADR-006: LLM for language, not recognition
- **Date:** 2026-11-28
- **Decision:** Claude Haiku 5.5 (default, behind a provider interface) turns confirmed glosses into Darija, MSA and French, and turns speech transcripts into closed-vocabulary gloss lists. Temperature 0, JSON output, validated.
- **Why:** No training needed for grammar and word order; validation keeps it from inventing content.
- **Alternatives:** Template-based generation; other LLMs (still possible via the interface).
- **Status:** Accepted

### ADR-007: Speech and voice providers
- **Date:** 2026-11-28
- **Decision:** ElevenLabs for TTS in all three languages (team tested Darija quality). Azure AI Speech for STT (`ar-MA`, `fr-FR`).
- **Why:** ElevenLabs Darija was tested as good. Azure Speech supports the Arabic (Morocco) locale and sits in the same cloud as the API.
- **Alternatives:** Whisper, browser Web Speech API.
- **Status:** Accepted

### ADR-008: Git flow main + dev + short-lived feature branches
- **Date:** 2026-11-28
- **Decision:** See `git-workflow.md`.
- **Why:** Professional, reviewable history without a staging branch that would duplicate the dev preview for a 3-person, 36-hour build.
- **Alternatives:** Separate staging branch (rejected), trunk-only (less reviewable).
- **Status:** Accepted

### ADR-009: Azure fast transcription for `/asr`
- **Date:** 2026-11-28
- **Decision:** `/asr` calls the Azure AI Speech fast transcription API (`speechtotext/transcriptions:transcribe`, api-version 2024-11-15), not the short-audio REST endpoint.
- **Why:** Chromium's MediaRecorder produces webm/opus. The short-audio endpoint accepts only WAV and OGG/Opus, so it would need server-side transcoding (ffmpeg in the image) or a browser-specific recorder. Fast transcription takes webm, ogg and wav directly and returns the duration and per-phrase confidence.
- **Alternatives:** Short-audio REST plus ffmpeg transcoding (more code and a native dependency); the Speech SDK (heavier, file and stream oriented).
- **Status:** Accepted. `ar-MA` support on fast transcription must be confirmed with the real key (`known-issues.md` #8)

### ADR-010: Schema-constrained output instead of temperature 0
- **Date:** 2026-11-28
- **Decision:** LLM calls send no `temperature`. Output is constrained by a JSON schema (`output_config.format`) at `effort: low`, then validated by Pydantic and the content rules, with one retry.
- **Why:** Claude Haiku 5.5 rejects any non-default sampling parameter with HTTP 400, so "temperature 0" cannot be sent. The schema plus validation gives what temperature 0 was for: well-formed output that adds nothing unsigned.
- **Alternatives:** An older model that accepts `temperature`.
- **Status:** Proposed (Haroun). Needs Fatih's approval because it changes the LLM rule in `security.md` and `backend/CLAUDE.md`

### ADR-013: Everything on Azure Container Apps in Spain Central
- **Date:** 2026-11-28
- **Decision:** The API and the front end both run as Container Apps in one environment in `spaincentral` (`ishara-api-dev|prod`, `ishara-web-dev|prod`). The front end is the Next.js static export served by nginx (`infra/web/`). Images are built with Docker on the GitHub Actions runner, pushed to Azure Container Registry, and pulled with a pull-only ACR token (`ishara-apps`, scope map `ishara-pull`). The subscription does not permit ACR Tasks, so `az acr build` is not available, and the Container Apps environment is an Express environment, which rejects identity-based registry pulls and drops registry entries that no image uses (`infra/azure/deploy-app.sh` sets image and registry together on an app's first deploy). GitHub Actions signs in to Azure with OIDC through a user-assigned managed identity with federated credentials (the university tenant does not allow app registrations). Speech lives in `germanywestcentral`, the nearest allowed region offering it. `infra/azure/provision.sh` creates everything.
- **Why:** The Azure for Students subscription only allows `spaincentral`, `belgiumcentral`, `germanywestcentral`, `austriaeast` and `italynorth`, and Static Web Apps is offered in none of them. Container Apps with nginx keeps the CSP and Permissions-Policy headers `security.md` requires, scales to zero in dev, and puts both apps next to each other. Spain Central is the allowed region closest to Morocco and also offers Speech. ACR with a managed identity avoids a long-lived registry password that GitHub Container Registry would need for a private repo. OIDC avoids storing an Azure password in GitHub.
- **Alternatives:** Storage static website (no custom headers without Front Door); GitHub Container Registry (needs a PAT stored in Azure).
- **Status:** Accepted. Supersedes the Static Web Apps and GitHub Container Registry parts of ADR-002

---

## Change Log
- 2026-11-28 15:10 UTC | ADR-013: images pulled with a pull-only ACR token (Express environment) | Haroun (fix/ci-registry-token)
- 2026-11-28 05:30 UTC | ADR-013: Container Apps in Spain Central for API and front end, ACR, OIDC | Haroun (feat/be-api)
- 2026-11-28 02:10 UTC | ADR-009 (Azure fast transcription), ADR-010 (schema-constrained output instead of temperature 0, proposed) | Haroun (feat/be-api)
- 2026-11-28 00:30 UTC | ADR-001 to ADR-008 recorded from team decisions | Fatih
