# ai/CLAUDE.md: Ishara models and data

> Adds to the root `CLAUDE.md`; never overrides it. Owner: **Fatih**.

## What this package is

`ishara`: the single home of keypoint extraction, feature preprocessing, segmentation, model definitions, data preparation, training, held-out evaluation and ONNX export. The worker imports it at runtime; training uses it offline. Whatever this package says a feature is, that is what a feature is everywhere.

## Stack

Python 3.11, NumPy, MediaPipe (pose, hands, face landmarks), PyTorch, ONNX + ONNX Runtime, PyYAML configs, pytest. GPU for training wherever Fatih chooses.

## Data

- Public datasets only (ADR-003), stored in `AI_DATA_DIR`, never in git:
  - MSL, Maarouf et al. 2025 (Mendeley 85hhbtykrp): main training source and clip library. Re-extract features from its videos; do not train on its .npy keypoints (no face points, different extractor).
  - MoSL, Ben Zaid et al. 2025 (Mendeley 23phgyt3mt): labels only on Mendeley; use for gloss naming and cross-checking.
  - Optional pre-training: KArSL, Google ISLR.
- Credit both under CC BY 4.0 in the README and the app.
- Vocabulary is chosen by examples per gloss after preparation. Write the counts to `reports/vocab_counts.csv` and the chosen list to `vocab.json`.

## Rules

- `src/ishara/features/` is a **sensitive surface**: any change bumps `__feature_version__` and requires re-exporting models. Confirm before changing it.
- Features per frame: pose 0..24 + hands 2x21 + `FACE_POINTS` subset (94 landmarks), centred on the shoulder midpoint (pose 11, 12), scaled by shoulder width, hands also wrist-centred and palm-scaled, missing hand = zeros + presence flag, positions + velocities. Pose keeps points 0..24 (legs are guessed when off-screen); `FACE_POINTS` has 27 points. `FEATURE_DIM` (716) is computed, never typed by hand.
- Report accuracy (isolated) or sign error rate (continuous) **only on held-out signers**. Every reported number states the split, the vocabulary size and the model version. MSL has no signer ids: its numbers are leave-one-clip-out and must say so. Use the fixed split in `ishara.data.splits`: tune and calibrate only on the calibration half; the test half is for reporting (ADR-013).
- Seeds fixed; configs in `configs/*.yaml`; each run writes its config, metrics and git SHA to `AI_RUNS_DIR`.
- Export: ONNX with fixed input shapes, `vocab.json`, `manifest.json` (model type, input shape, feature version, confidence threshold, held-out metrics, dataset credits). `python -m ishara.export --check` must pass parity against PyTorch.
- Model: one encoder (64 x FEATURE_DIM, 3 depthwise Conv1D blocks + 2 Transformer layers, 256-d unit embedding) recognising signs by cosine to MSL reference clips; pause segmenter between signs; CTC deferred. See ADR-011. No synthetic or self-recorded data.
- The worker imports only the runtime: `ishara.features.extract.HolisticExtractor`, `ishara.segment.PauseSegmenter`, `ishara.recognise.Recogniser` (numpy, onnxruntime, mediapipe; no torch). The worker passes each frame's capture time in seconds and its rotation metadata; it does not rotate, resize or resample frames itself.
- LLM prompts for `/translate` and `/gloss` live in `backend/app/prompts/` (versioned files); Fatih owns their content.

## Structure (target)

```
src/ishara/config.py     every tunable constant
src/ishara/features/     layout.py, extract.py, normalise.py, FACE_POINTS, FEATURE_DIM, __feature_version__
src/ishara/segment/      pause.py (hands-down pause segmenter)
src/ishara/models/       encoder.py (Encoder, CosFace, PrototypeRecogniser), dtw.py (baseline)
src/ishara/data/         hf_landmarks.py, msl.py, clips.py, packed.py, augment.py, splits.py
src/ishara/recognise.py  runtime for the worker (ONNX -> contract recognition JSON)
src/ishara/train.py, eval.py, eval_segmentation.py, eval_robustness.py, eval_portrait.py, export.py, deploy.py,
data/references.py (enrol a signer's recordings as reference clips)
configs/                 *.yaml
reports/                 vocab_counts.csv, eval summaries (small text files only)
tests/                   feature shape and normalisation tests, export parity test
```

## Verify

`ruff check . && pytest`. For feature or model changes: run `python -m ishara.eval --run <dir> --test minds|msl` and paste the metric lines into the PR. For exports: `python -m ishara.export --check ...`.
