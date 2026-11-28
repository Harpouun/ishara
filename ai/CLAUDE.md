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
- Features per frame: pose 33 + hands 2x21 + `FACE_POINTS` subset, centred on the shoulder midpoint (pose 11, 12), scaled by shoulder width, missing hand = zeros, positions + velocities. `FEATURE_DIM` is computed, never typed by hand.
- Report accuracy (isolated) or sign error rate (continuous) **only on held-out signers**. Every reported number states the split, the vocabulary size and the model version.
- Seeds fixed; configs in `configs/*.yaml`; each run writes its config, metrics and git SHA to `AI_RUNS_DIR`.
- Export: ONNX with fixed input shapes, `vocab.json`, `manifest.json` (model type, input shape, feature version, confidence threshold, held-out metrics, dataset credits). `python -m ishara.export --check` must pass parity against PyTorch.
- Models: sliding-window classifier with a "no sign" class; isolated model A (64 x FEATURE_DIM, Conv1D + 2 Transformer layers, BiGRU baseline) with DTW nearest-neighbour fallback; CTC model B (up to 1024 frames, vocab 0 = blank, 1 = `<fs>`, synthetic sentences from chained isolated clips). See ADR-004.
- LLM prompts for `/translate` and `/gloss` live in `backend/app/prompts/` (versioned files); Fatih owns their content.

## Structure (target)

```
src/ishara/features/     extract.py, normalise.py, FACE_POINTS, FEATURE_DIM, __feature_version__
src/ishara/segment/      hands-up/down segmenter
src/ishara/models/       sliding.py, isolated.py, dtw.py, ctc.py
src/ishara/data/         prepare.py (videos -> features), splits.py (held-out signers), synth.py (chained sentences)
src/ishara/train.py, eval.py, export.py
configs/                 *.yaml
reports/                 vocab_counts.csv, eval summaries (small text files only)
tests/                   feature shape and normalisation tests, export parity test
```

## Verify

`ruff check . && pytest`. For feature or model changes: run `python -m ishara.eval --heldout <id>` and paste the metric line into the PR. For exports: `python -m ishara.export --check`.
