# Ishara

Real-time interpreter between Moroccan Sign Language (MoSL) and spoken Darija, Arabic and French, built for service counters.

A deaf person signs to the camera; the hearing person reads and hears the message. The hearing person speaks; the deaf person sees the signs and the written words. No app to install, no login, nothing stored.

Built at the neoCedrus Hackathon 2026 (Al Akhawayn University, theme: Tech for Inclusivity) by Fatih Kettani (AI), Zakaria (front end) and Haroun (back end).

---

## How it works

```
Phone camera --WebRTC--> LiveKit --> Worker: keypoints (pose, hands, face) -> segmenter -> sign recogniser
                                        |
                          recognised signs (deaf person confirms)
                                        v
                         API: LLM -> Darija / Arabic / French text -> ElevenLabs voice

Hearing person's speech --> Azure Speech --> LLM picks signs from our vocabulary --> sign clips + text
```

Details: [`CLAUDE_DOCS/architecture.md`](CLAUDE_DOCS/architecture.md) · API: [`CLAUDE_DOCS/api-contract.md`](CLAUDE_DOCS/api-contract.md) · Security: [`CLAUDE_DOCS/security.md`](CLAUDE_DOCS/security.md) · Decisions: [`CLAUDE_DOCS/decisions.md`](CLAUDE_DOCS/decisions.md)

## Repository

| Folder | What | Stack |
|---|---|---|
| `frontend/` | Counter web app (PWA) | Next.js, TypeScript, Tailwind, LiveKit client |
| `backend/` | API: sessions, translation, speech, voice | FastAPI, Python 3.11 |
| `worker/` | Real-time sign recognition | Python, LiveKit Agents, ONNX Runtime |
| `ai/` | Features, models, training, evaluation | PyTorch, MediaPipe |
| `contracts/` | OpenAPI schema and message examples | JSON |

Workflow: feature branches into `dev`, releases into `main`. See [`CLAUDE_DOCS/git-workflow.md`](CLAUDE_DOCS/git-workflow.md).

## Run locally

See the Commands section of [`CLAUDE.md`](CLAUDE.md). Copy each app's `.env.example` to `.env` first.

## Limits (honest scope)

Ishara v1 recognises a limited vocabulary of isolated and chained signs. Fluent continuous MoSL with full facial grammar is the long-term goal and needs data collected with deaf signers. MoSL accuracy is leave-one-clip-out, since the public MoSL dataset does not identify its signers; unseen-signer accuracy is measured on other sign languages. None of the team are native signers.

## Data credits

- MSL dataset: Maarouf et al., 2025, Mendeley Data, doi:10.17632/85hhbtykrp, CC BY 4.0
- MoSL dataset: Ben Zaid et al., 2025, Mendeley Data, doi:10.17632/23phgyt3mt, CC BY 4.0 (labels; videos not distributed)
- Encoder pre-training landmarks: Hugging Face `danielelvs/{ksl,minds,ufop,include50}_mediapipe` (MIT), derived from KSL, MINDS-Libras, LIBRAS-UFOP and INCLUDE-50; source licences to be confirmed before public release
- MediaPipe Holistic Landmarker model: Google, Apache 2.0
