# worker/CLAUDE.md: Ishara inference worker

> Adds to the root `CLAUDE.md`; never overrides it. Owners: **Haroun** (LiveKit plumbing, Docker, deploy) and **Fatih** (recognition: segmenter, model loading, decoding). Changes to recognition logic need Fatih.

## What this service is

A LiveKit agent that joins each conversation room, subscribes to the deaf person's `sign-cam` track, turns frames into features with the `ishara` package, segments signing, runs the recogniser, and publishes status and recognition JSON on the data channel. It holds no provider keys except LiveKit's.

## Stack

Python 3.11, `livekit-agents` / `livekit` (`rtc.VideoStream`), the `ishara` package from `../ai` (installed editable), ONNX Runtime (CUDA provider when `DEVICE=cuda`), MediaPipe (via `ishara.features`). Docker image, runs on CPU in Azure Container Apps (ADR-014); GPU host TBD.

## Rules

- **Never reimplement features or preprocessing.** Call `ishara.features` only. If something is missing there, it is an `ai/` change owned by Fatih.
- On start, load `recogniser-<MODEL_VERSION>.onnx`, `vocab.json` and `manifest.json`; refuse to start if the manifest's feature version differs from `ishara.__feature_version__`.
- Process frames in memory; never write frames, keypoints or segments to disk. Bound every buffer (1024 frames per segment max).
- Keep the event loop free: run keypoint extraction and inference in a thread or process pool; drop frames rather than queueing without limit, and emit `quality.warning: low_fps` when effective fps falls under `MIN_FPS`.
- Emit exactly the messages in `CLAUDE_DOCS/api-contract.md` (topic `ishara`, `"v": 1`). Validate incoming `control.*` messages; ignore everything else.
- Must run on CPU (`DEVICE=cpu`) for local development and as a fallback while the GPU host is undecided.
- Log room id, segment id, timings, model version, error codes. Never log recognised glosses.

## Structure (target)

```
worker/__main__.py     agent entrypoint (python -m worker dev|start)
worker/agent.py        room join, track subscription, data-channel publishing
worker/pipeline.py     frame -> ishara.features -> segmenter -> recogniser -> JSON
worker/models.py       artifact download, manifest checks, ONNX session
worker/messages.py     Pydantic models for every data-channel message
tests/                 pipeline test on a recorded keypoint fixture (no video in git)
Dockerfile
```

## Verify

`ruff check . && pytest`. For pipeline changes, run `python -m worker dev` against the dev LiveKit project, sign 3 known signs and confirm `signing.started`, `signing.ended` and `recognition.final` arrive in the browser. Report end-of-signing to `recognition.final` latency in the PR.
