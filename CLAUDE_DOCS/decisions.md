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
- **Status:** Superseded by ADR-011 (2026-11-28)

### ADR-005: Keypoints include face
- **Date:** 2026-11-28
- **Decision:** Pose 33 + hands 2x21 + a face subset. Exact face points defined once in `ishara.features.FACE_POINTS`.
- **Update:** as built, pose keeps points 0..24 (MediaPipe guesses the legs when off-screen) and `FACE_POINTS` has 27 points: 94 landmarks, 716 features per frame.
- **Why:** Facial expressions carry MoSL grammar (questions, negation).
- **Alternatives:** Pose + hands only (75 points, matches dataset .npy).
- **Status:** Accepted

### ADR-006: LLM for language, not recognition
- **Date:** 2026-11-28
- **Decision:** Claude Haiku 5.5 (default, behind a provider interface) turns confirmed glosses into Darija, MSA and French, and turns speech transcripts into closed-vocabulary gloss lists. Temperature 0 (superseded by ADR-010: schema-constrained output), JSON output, validated.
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
- **Status:** Accepted (proposed by Haroun, approved by Fatih 2026-11-29; `security.md` and `backend/CLAUDE.md` updated)

### ADR-011: One embedding recogniser with sign prototypes, pause segmentation; CTC deferred
- **Date:** 2026-11-28
- **Decision:** One encoder (Linear, 3 depthwise Conv1D blocks, 2 Transformer layers, attention pooling, 256-d unit embedding; 1.24M parameters) recognises a sign by cosine similarity to reference clips of each vocabulary sign. The deaf person lowers their hands briefly after each sign; `ishara.segment.PauseSegmenter` cuts there and each piece is recognised as one isolated sign. The exported ONNX has the prototypes built in and outputs one score per sign.
- **Why:** The public MoSL data has about one clip per sign, so a classifier per sign cannot be trained; an embedding learned from other sign languages plus MoSL reference clips can. Lab results (unseen signs, unseen signers): 20 signs, 3 reference signers, 85% top-1 / 97% top-3 (DTW 64%); MSL test half (leave-one-clip-out), 10 signs, 65% top-1 / 73% top-3 for `isolated-a-0.4`. Separating signs in chained clips of an unseen signer: with a 0.33 s hands-down pause the shipped segmenter found the right number of signs 98% of the time (28% sign error rate); without a pause 47%; sliding windows (77%) and speed minima (over 100%) failed. CTC needs continuous MoSL data that does not exist publicly. Details: `ai/reports/eval-2026-11-28.md`.
- **Alternatives:** Sliding-window classifier with a "no sign" class (tested, fails without pauses); DTW nearest neighbour (kept as an evaluation baseline, 13 to 30 points worse); CTC (deferred).
- **Status:** Accepted

### ADR-012: Encoder pre-training on public landmark datasets with signer ids
- **Date:** 2026-11-28
- **Decision:** Train the encoder on MediaPipe Holistic landmarks of KSL, MINDS-Libras, LIBRAS-UFOP and INCLUDE-50 (Hugging Face `danielelvs/*_mediapipe`, 34 signers, 193 signs) plus the MSL glosses that have a single clip. MSL glosses with 2+ clips are never trained on; they measure accuracy.
- **Why:** Variety of signers in training is what makes the embedding transfer to new people (KSL's 20 signers drive most of the gain). These landmarks come from MediaPipe Holistic, the same landmark set as our extractor, and only our columns are downloaded.
- **Alternatives:** Google ISLR (needs a Kaggle account; not pursued), KArSL (videos on request).
- **Status:** Accepted. Source licences of the four corpora must be confirmed before any public release (`known-issues.md` #17)

### ADR-013: Clean evaluation split and early stopping
- **Date:** 2026-11-28
- **Decision:** MSL glosses with 2+ clips are split once by gloss (`ishara.data.splits`, seed 0) into a calibration half (model selection, confidence threshold) and a test half (reported only); exact duplicate clips are dropped; the demo vocabulary's measurable signs are always in the test half. The encoder trains for 23 epochs instead of 60.
- **Why:** The first numbers calibrated the threshold on the same clips they reported, which overstated "right when confident" (claimed 75%, measured 73% on a clean half). A validation curve showed overfitting: training accuracy reached 100% while held-out signers stayed near 89%, and MoSL accuracy on the calibration half peaked near epoch 23, then fell from 59% to 52% by epoch 60. On the untouched test half, 23 epochs beat 60 for both seeds tried (top-3 +4 to +7 points, top-1 +2 to +6 points at 10 to 40 signs). Details: `ai/reports/eval-2026-11-28.md` section 4.
- **Alternatives:** Mirror test-time augmentation (no measurable gain, not shipped); holding out validation signers in the final model (costs about 1,000 training clips; used only to draw the curve).
- **Status:** Accepted

### ADR-014: Everything on Azure Container Apps in Spain Central
- **Date:** 2026-11-28
- **Decision:** The API, the front end and the inference worker run as Container Apps in one environment in `spaincentral` (`ishara-api-dev|prod`, `ishara-web-dev|prod`, `ishara-worker-dev|prod`). The worker runs on CPU (2 vCPU, 4 GiB, no ingress: it dials out to LiveKit Cloud, one replica always running) until the lead picks a GPU host (ADR-002). The front end is the Next.js static export served by nginx (`infra/web/`). Images are built with Docker on the GitHub Actions runner, pushed to Azure Container Registry, and pulled with a pull-only ACR token (`ishara-apps`, scope map `ishara-pull`, read on the three app repositories). The subscription does not permit ACR Tasks, so `az acr build` is not available, and the Container Apps environment is an Express environment, which rejects identity-based registry pulls and drops registry entries that no image uses (`infra/azure/deploy-app.sh` sets image and registry together on an app's first deploy). GitHub Actions signs in to Azure with OIDC through a user-assigned managed identity with federated credentials (the university tenant does not allow app registrations). Speech lives in `germanywestcentral`, the nearest allowed region offering it. `infra/azure/provision.sh` creates everything.
- **Why:** The Azure for Students subscription only allows `spaincentral`, `belgiumcentral`, `germanywestcentral`, `austriaeast` and `italynorth`, and Static Web Apps is offered in none of them. Container Apps with nginx keeps the CSP and Permissions-Policy headers `security.md` requires, scales to zero in dev, and puts both apps next to each other. Spain Central is the allowed region closest to Morocco and also offers Speech. ACR with a managed identity avoids a long-lived registry password that GitHub Container Registry would need for a private repo. OIDC avoids storing an Azure password in GitHub.
- **Alternatives:** Storage static website (no custom headers without Front Door); GitHub Container Registry (needs a PAT stored in Azure).
- **Status:** Accepted. Supersedes the Static Web Apps and GitHub Container Registry parts of ADR-002

---

### ADR-015: Reject movements that match no vocabulary sign
- **Date:** 2026-11-28
- **Decision:** `ishara.recognise` returns a removed `no_sign` span instead of a sign when a hand is seen in under 10% of the sign's frames or its best cosine score is below the manifest's `score_floor`. The export calibrates the floor to keep 80% of right answers on the MSL calibration half.
- **Why:** End-to-end tests showed words the person never signed: with 12 prototypes and a softmax over them, any movement (or none) becomes one of the 12, often above the confidence threshold. A floor on the raw cosine is the only signal that says "none of them". Test half: 94% of right answers kept, 65% of wrong and out-of-vocabulary answers rejected. A gap the deaf person can fill is safer than a word they did not sign (principle 1). The contract already had `removed.reason = no_sign`, so nothing downstream changes.
- **Alternatives:** a learned "no sign" class (needs negative training data we do not have; the lab's sliding-window "no sign" prototypes failed, ADR-011); raising the softmax threshold (still relative, cannot reject when every score is low).
- **Status:** Accepted

---

### ADR-016: Correct landmarks for the frame's shape at extraction (feature version 2)
- **Date:** 2026-11-28
- **Decision:** `ishara.features.extract.HolisticExtractor` rescales landmark y as if every frame were 16:9 (`to_reference_aspect`, `REFERENCE_ASPECT`), from the shape of the upright frame. Feature version 2. The segmenter, the recogniser, training data and reference clips all receive corrected landmarks, so no consumer needs the frame's shape; the segmenter-only aspect argument of PR #12 is removed. Packed MSL landmarks were migrated with each video's frame size (identical to re-extraction).
- **Why:** MediaPipe x and y are fractions of frame width and height, so a portrait phone frame changes body proportions by (16/9)^2: real 9:16 crops of the MSL test half fell from 65% to 44% top-1, and the end-to-end tests saw 6 of 12 sign clips right. Corrected: 55%, and 9 of 12 right with no wrong guess on the clips except the one also wrong in landscape. 16% of MSL clips are portrait videos, so the same correction also raised the ordinary test half from 61% to 65% (10 signs). One correction at extraction keeps preprocessing in one place (CLAUDE.md).
- **Alternatives:** passing the aspect to each consumer (PR #12 did it for the segmenter; the recogniser and data would each need it); aspect augmentation alone (cannot undo a known 3.2x distortion); retraining on corrected data (measured: below the shipped encoder with corrected references, `ai/reports` section 4).
- **Status:** Accepted

---

### ADR-017: Enrol reference clips from recordings; vocabulary beyond MSL
- **Date:** 2026-11-28
- **Decision:** `ishara.data.references` turns recordings (`<videos>/<gloss_id>/*.mp4`, repetitions separated by lowering the hands) into reference clips through the worker's own extractor and segmenter. `ishara.export --references` adds them to each sign's MSL clips; a vocabulary entry without `msl_gloss` relies on them alone, and `ishara.data.clips` cuts its playback clip from the first repetition. The MSL split stays fixed by `SPLIT_VOCAB` (vocab-v1) whatever vocabulary is exported. `configs/vocab-v2.json`: 22 signs for pharmacy sentences, each from one source: 16 MoSL signs from MSL and 6 Arabic Sign Language signs from KArSL (`ishara.data.karsl`: pain, headache, fever, sick, two, three), whose MediaPipe landmarks are published (CC BY-SA 4.0) with the source frame shape recovered from body proportions. KArSL playback clips are skeleton renderings, since only landmarks are published.
- **Why:** The demo needs whole sentences (I, pain, fever, two, day, medicine, yes, no) and MSL has none of those signs. The recogniser compares against reference clips, so new signs need recordings, not retraining (minutes on CPU). More reference signers measured as the largest gain (72% to 85% on MINDS, `ai/reports` section 1).
- **Alternatives:** Ben Zaid's MoSL dataset has I, pain, cough, two, how much and yes as MoSL signs, but its videos are not public (requested from the authors; replaces the KArSL signs when it arrives); retraining a classifier (needs many clips per sign). No source has I, cough, how much or no, so they are not in vocab-v2.
- **Update (vocab-v3, `isolated-a-0.6`):** a sign with KArSL references from 3 signers is recognised far better for a new signer than an MSL sign with one or two clips (held-out signer 89 to 100% against leave-one-clip-out 0 to 67% for eat, help, water). vocab-v3 moves eat, help, doctor and medicine to KArSL and adds cold, allergy and diarrhea: 25 signs, 91% mean right per measurable sign against 85% for vocab-v2 (`ai/reports` section 6). Child and thank you stay MSL: their KArSL versions measured worse in this vocabulary.
- **Status:** Accepted. Enrolled signs are signer-dependent (known-issues #21)

---

## Change Log
- 2026-11-29 08:00 UTC | ADR-010 accepted; ADR-005 as built (pose 25, 94 landmarks); ADR-006 temperature points to ADR-010 | Fatih (fix/docs-pitch-consistency)
- 2026-11-29 00:30 UTC | ADR-017 update: vocab-v3, 25 signs | Fatih (feat/ai-vocab-v3)
- 2026-11-28 23:30 UTC | ADR-017: vocab-v2 sources (MSL + KArSL), 22 signs | Fatih (feat/ai-enrolled-references)
- 2026-11-28 22:30 UTC | ADR-017 enrolled reference clips | Fatih (feat/ai-enrolled-references)
- 2026-11-28 21:00 UTC | ADR-016 aspect correction at extraction; ADR-011 numbers for isolated-a-0.4 | Fatih (fix/ai-portrait-aspect)
- 2026-11-28 19:30 UTC | ADR-015 rejection of non-vocabulary movements | Fatih (fix/ai-open-set-rejection, after Haroun's end-to-end findings)
- 2026-11-28 16:17 UTC | ADR-014: worker apps `ishara-worker-dev|prod` on CPU; pull scope map covers `ishara-worker` | Haroun (feat/infra-configure)
- 2026-11-28 15:10 UTC | ADR-014: images pulled with a pull-only ACR token (Express environment) | Haroun (fix/ci-registry-token)
- 2026-11-28 14:45 UTC | ADR-013 clean split and early stopping; ADR-011 numbers updated to the clean test half | Fatih (feat/ai-recogniser)
- 2026-11-28 13:30 UTC | ADR-004 superseded by ADR-011 (embedding recogniser, pause segmentation, CTC deferred); ADR-012 pre-training data | Fatih (feat/ai-recogniser, lab evaluation)
- 2026-11-28 05:30 UTC | ADR-014 (numbered 013 on feat/be-api): Container Apps in Spain Central for API and front end, ACR, OIDC | Haroun (feat/be-api)
- 2026-11-28 02:10 UTC | ADR-009 (Azure fast transcription), ADR-010 (schema-constrained output instead of temperature 0, proposed) | Haroun (feat/be-api)
- 2026-11-28 00:30 UTC | ADR-001 to ADR-008 recorded from team decisions | Fatih
