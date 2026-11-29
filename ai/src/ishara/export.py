"""Export the deployable recogniser into one directory the worker loads as a whole:
recogniser-<version>.onnx, vocab.json (API shape), manifest.json, holistic_landmarker.task (MediaPipe).

python -m ishara.export --run <run dir> --vocab configs/vocab-v1.json --version isolated-a-0.1 --out <dir>
    --landmarker <holistic_landmarker.task>
python -m ishara.export --check --run <run dir> --vocab configs/vocab-v1.json --out <dir>/<version>
    re-runs ONNX vs PyTorch parity on the test input of an existing export.
Reference clips per vocabulary entry: "msl_gloss" (MSL clips), "karsl_sign" (KArSL clips, ishara.data.karsl), and
--references <name> (repeatable, enrolled clips from ishara.data.references, matched by gloss_id).
"""

import argparse
import hashlib
import json
import shutil
import sys
import time
from pathlib import Path

import numpy as np
import torch

from ishara import config as C
from ishara.data.msl import norm_gloss
from ishara.data.packed import Clip, load_packed
from ishara.data.splits import SPLIT_VOCAB, demo_glosses, split_msl
from ishara.features import FACE_POINTS, FEATURE_DIM, POSE_POINTS, __feature_version__, model_input
from ishara.models.encoder import Encoder, PrototypeRecogniser
from ishara.recognise import FIRST_SIGN_INDEX, LANDMARKER_FILE, hand_frame_share, softmax
from ishara.train import embed

PARITY_TOLERANCE = 1e-4
OPSET = 17
CALIBRATION_EPISODES = 300
CREDITS = [
    "MSL dataset: Maarouf et al., 2025, Mendeley Data, doi:10.17632/85hhbtykrp, CC BY 4.0 (reference clips)",
    "Encoder pre-training landmarks: Hugging Face danielelvs/{ksl,minds,ufop,include50}_mediapipe, derived from "
    "KSL, MINDS-Libras, LIBRAS-UFOP and INCLUDE-50 (source licences to confirm before public release)",
    "KArSL-502 (Sidig et al., ACM TALLIP 2021), MediaPipe landmarks via Kaggle tfmohamedyahia/kars502-pose-75, "
    "CC BY-SA 4.0 (reference clips of signs marked karsl)",
]


def reference_clips(vocab_cfg: list[dict], references: list[str]) -> list[tuple[list[Clip], list[Clip]]]:
    """(dataset clips from MSL or KArSL, enrolled clips) per vocabulary sign, in vocabulary order. One dataset per
    sign: averaging two sign languages' versions of a word would match neither."""
    msl = load_packed("msl")
    glosses = [norm_gloss(c.label.split("::", 1)[1]) for c in msl]
    karsl = load_packed("karsl") if any("karsl_sign" in v for v in vocab_cfg) else []
    enrolled = [c for name in references for c in load_packed(name)]
    out = []
    for v in vocab_cfg:
        if "msl_gloss" in v and "karsl_sign" in v:
            raise SystemExit(f"{v['gloss_id']}: give msl_gloss or karsl_sign, not both")
        own = [c for c, g in zip(msl, glosses, strict=True) if v.get("msl_gloss") and g == v["msl_gloss"]]
        own += [c for c in karsl if "karsl_sign" in v and c.label.split("::", 1)[1] == str(v["karsl_sign"])]
        rec = [c for c in enrolled if c.label.split("::", 1)[1] == v["gloss_id"]]
        if not own and not rec:
            raise SystemExit(f"no reference clip for {v['gloss_id']} (no dataset clip and no enrolled recording)")
        out.append((own, rec))
    return out


def build(run: Path, per_sign: list[tuple[list[Clip], list[Clip]]]) -> tuple[PrototypeRecogniser, list[int]]:
    encoder = Encoder(FEATURE_DIM).eval()
    encoder.load_state_dict(torch.load(run / "encoder.pt", map_location="cpu"))
    refs, owner = [], []
    for k, (own, rec) in enumerate(per_sign):
        refs.append(embed(encoder, own + rec, "cpu"))
        owner += [k] * (len(own) + len(rec))
    model = PrototypeRecogniser(encoder, torch.cat(refs), torch.tensor(owner), len(per_sign)).eval()
    return model, owner


def test_input(per_sign: list[tuple[list[Clip], list[Clip]]]) -> tuple[torch.Tensor, torch.Tensor]:
    own, rec = per_sign[0]
    x, m = model_input((own + rec)[0].raw)
    return torch.from_numpy(x[None]), torch.from_numpy(m[None])


def enrolled_check(encoder: Encoder, per_sign: list[tuple[list[Clip], list[Clip]]], floor: float) -> dict | None:
    """Each enrolled repetition against prototypes built from every other reference clip, with the live rejection
    rules. Same signer as the references, so this checks the recordings, it is not a held-out accuracy."""
    rows = [(k, c) for k, (_, rec) in enumerate(per_sign) for c in rec]
    if not rows:
        return None
    clips = [c for own, rec in per_sign for c in own + rec]
    owner = np.array([k for k, (own, rec) in enumerate(per_sign) for _ in own + rec])
    z = embed(encoder, clips, "cpu").numpy()
    index = {id(c): i for i, c in enumerate(clips)}
    right = rejected = 0
    per_gloss: dict[int, list[int]] = {}
    for k, clip in rows:
        i = index[id(clip)]
        keep = np.arange(len(clips)) != i
        protos = np.stack(
            [
                z[keep & (owner == j)].mean(0) if (keep & (owner == j)).any() else np.zeros(z.shape[1])
                for j in range(len(per_sign))
            ]
        )
        protos /= np.maximum(np.linalg.norm(protos, axis=1, keepdims=True), 1e-9)
        scores = protos @ z[i]
        if hand_frame_share(clip.raw) < C.MIN_HAND_FRAME_SHARE or scores.max() < floor:
            rejected += 1
            outcome = 1
        elif int(scores.argmax()) == k:
            right += 1
            outcome = 0
        else:
            outcome = 2
        per_gloss.setdefault(k, [0, 0, 0])[outcome] += 1
    return {
        "note": "enrolled signer's own repetitions, leave-one-clip-out: checks the recordings, not held-out accuracy",
        "repetitions": len(rows),
        "right": round(right / len(rows), 3),
        "rejected": round(rejected / len(rows), 3),
        "per_sign_right_rejected_wrong": {k: v for k, v in sorted(per_gloss.items())},
    }


def parity(model: PrototypeRecogniser, onnx_path: Path, x: torch.Tensor, m: torch.Tensor) -> float:
    import onnxruntime as ort

    with torch.no_grad():
        scores, z = model(x, m)
    sess = ort.InferenceSession(str(onnx_path), providers=["CPUExecutionProvider"])
    o_scores, o_z = sess.run(None, {"features": x.numpy(), "mask": m.numpy()})
    return float(max(np.abs(o_scores - scores.numpy()).max(), np.abs(o_z - z.numpy()).max()))


def _episodes_confidence(encoder: Encoder, clips, way: int, rng) -> np.ndarray:
    """(confidence, correct) for leave-one-clip-out episodes of the vocabulary's size."""
    z = embed(encoder, clips, "cpu")
    by: dict[str, list[int]] = {}
    for i, c in enumerate(clips):
        by.setdefault(c.label, []).append(i)
    multi = [g for g, ids in by.items() if len(ids) >= 2]
    out = []
    for _ in range(CALIBRATION_EPISODES):
        cls = rng.choice(multi, min(way, len(multi)), replace=False)
        enrol, query = zip(*[rng.choice(by[g], 2, replace=False) for g in cls], strict=True)
        for row, true in zip((z[list(query)] @ z[list(enrol)].T).numpy(), range(len(cls)), strict=True):
            p = softmax(row, C.SCORE_TEMPERATURE)
            out.append((float(p.max()), float(int(p.argmax()) == true)))
    return np.array(out)


def calibrate(encoder: Encoder, demo: list[str], way: int) -> tuple[float, dict]:
    """Threshold at which predictions are right THRESHOLD_TARGET_PRECISION of the time on the MSL calibration half;
    reported on the untouched test half (ishara.data.splits)."""
    split = split_msl(demo)
    cal = _episodes_confidence(encoder, split.calib, way, np.random.default_rng(C.SEED))
    cal = cal[np.argsort(-cal[:, 0])]
    precision = np.cumsum(cal[:, 1]) / np.arange(1, len(cal) + 1)
    ok = np.where(precision >= C.THRESHOLD_TARGET_PRECISION)[0]
    thr = float(cal[ok[-1], 0]) if len(ok) else float(np.median(cal[:, 0]))
    test = _episodes_confidence(encoder, split.test, way, np.random.default_rng(C.SEED))
    above = test[:, 0] >= thr
    return round(thr, 4), {
        "calibrated_on": "MSL calibration half",
        "reported_on": "MSL test half",
        "episodes_way": way,
        "test_share_confident": round(float(above.mean()), 3),
        "test_top1_when_confident": round(float(test[above, 1].mean()), 3) if above.any() else None,
        "test_top1_overall": round(float(test[:, 1].mean()), 3),
    }


def _episodes_open_set(encoder: Encoder, clips, way: int, rng) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Best cosine score of (right answers, wrong answers, signs outside the enrolled set) over leave-one-clip-out
    episodes of the vocabulary's size. Glosses not enrolled in an episode stand in for movements that are not
    vocabulary signs."""
    z = embed(encoder, clips, "cpu").numpy()
    by: dict[str, list[int]] = {}
    for i, c in enumerate(clips):
        by.setdefault(c.label, []).append(i)
    multi = [g for g, ids in by.items() if len(ids) >= 2]
    right, wrong, outside = [], [], []
    for _ in range(CALIBRATION_EPISODES):
        cls = rng.choice(multi, min(way, len(multi)), replace=False)
        pairs = [rng.choice(by[g], 2, replace=False) for g in cls]
        enrolled = z[[p[0] for p in pairs]]
        for true, p in enumerate(pairs):
            s = z[p[1]] @ enrolled.T
            (right if int(s.argmax()) == true else wrong).append(float(s.max()))
        others = sorted(set(by) - set(cls))
        for g in rng.choice(others, min(way, len(others)), replace=False):
            outside.append(float((z[rng.choice(by[g])] @ enrolled.T).max()))
    return np.array(right), np.array(wrong), np.array(outside)


def score_floor(encoder: Encoder, demo: list[str], way: int) -> tuple[float, dict]:
    """Cosine floor below which a movement is rejected as no vocabulary sign: keeps SCORE_FLOOR_KEEP of the right
    answers on the MSL calibration half; reported on the untouched test half."""
    split = split_msl(demo)
    right, _, _ = _episodes_open_set(encoder, split.calib, way, np.random.default_rng(C.SEED))
    floor = float(np.quantile(right, 1 - C.SCORE_FLOOR_KEEP))
    right, wrong, outside = _episodes_open_set(encoder, split.test, way, np.random.default_rng(C.SEED))
    return round(floor, 4), {
        "calibrated_on": "MSL calibration half",
        "reported_on": "MSL test half",
        "episodes_way": way,
        "test_right_answers_kept": round(float((right >= floor).mean()), 3),
        "test_wrong_answers_rejected": round(float((wrong < floor).mean()), 3),
        "test_outside_vocabulary_rejected": round(float((outside < floor).mean()), 3),
        "min_hand_frame_share": C.MIN_HAND_FRAME_SHARE,
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", type=Path, required=True)
    ap.add_argument("--vocab", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--version")
    ap.add_argument("--landmarker", type=Path, help="MediaPipe holistic_landmarker.task shipped with the model")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--references", action="append", default=[], help="packed enrolled clips (ishara.data.references)")
    a = ap.parse_args()
    vocab_cfg = json.loads(a.vocab.read_text(encoding="utf-8"))
    per_sign = reference_clips(vocab_cfg, a.references)
    model, owner = build(a.run, per_sign)
    x, m = test_input(per_sign)

    if a.check:
        manifest = json.loads((a.out / "manifest.json").read_text(encoding="utf-8"))
        diff = parity(model, a.out / f"recogniser-{manifest['model_version']}.onnx", x, m)
        print(f"parity max abs diff {diff:.2e} (tolerance {PARITY_TOLERANCE})")
        sys.exit(0 if diff <= PARITY_TOLERANCE else 1)

    if not a.version or not a.landmarker:
        raise SystemExit("--version and --landmarker are required to export")
    out = a.out / a.version
    out.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(a.landmarker, out / LANDMARKER_FILE)
    landmarker_sha = hashlib.sha256((out / LANDMARKER_FILE).read_bytes()).hexdigest()
    onnx_path = out / f"recogniser-{a.version}.onnx"
    torch.onnx.export(
        model,
        (x, m),
        onnx_path,
        input_names=["features", "mask"],
        output_names=["scores", "embedding"],
        opset_version=OPSET,
        dynamo=False,
    )
    diff = parity(model, onnx_path, x, m)
    print(f"parity max abs diff {diff:.2e}")
    if diff > PARITY_TOLERANCE:
        raise SystemExit("ONNX parity check failed")
    # The MSL split is fixed by SPLIT_VOCAB (ADR-013), whatever vocabulary is exported.
    split_demo = demo_glosses(SPLIT_VOCAB)
    threshold, stats = calibrate(model.encoder, split_demo, len(vocab_cfg))
    floor, rejection = score_floor(model.encoder, split_demo, len(vocab_cfg))
    check = enrolled_check(model.encoder, per_sign, floor)
    if check:
        names = [v["gloss_id"] for v in vocab_cfg]
        check["per_sign_right_rejected_wrong"] = {
            names[k]: v for k, v in check["per_sign_right_rejected_wrong"].items()
        }
    vocab = [{"index": 0, "gloss_id": "blank", "gloss": "<blank>"}, {"index": 1, "gloss_id": "fs", "gloss": "<fs>"}]
    vocab += [
        {"index": FIRST_SIGN_INDEX + k, "gloss_id": v["gloss_id"], "gloss": v["gloss"]} for k, v in enumerate(vocab_cfg)
    ]
    (out / "vocab.json").write_text(json.dumps(vocab, ensure_ascii=False, indent=1), encoding="utf-8")
    run_cfg = json.loads((a.run / "config.json").read_text(encoding="utf-8"))
    evals = {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in a.run.glob("eval-*.json")}
    manifest = {
        "model_version": a.version,
        "model_type": "embedding-prototype",
        "feature_version": __feature_version__,
        "inputs": {"features": [1, C.WINDOW_FRAMES, FEATURE_DIM], "mask": [1, C.WINDOW_FRAMES]},
        "outputs": {"scores": [1, len(vocab_cfg)], "embedding": [1, C.EMBEDDING_DIM]},
        "confidence_threshold": threshold,
        "confidence": {"softmax_temperature": C.SCORE_TEMPERATURE, "calibration": stats},
        "score_floor": floor,
        "rejection": rejection,
        "reference_clips_per_sign": {
            v["gloss_id"]: {"karsl" if "karsl_sign" in v else "msl": len(own), "enrolled": len(rec)}
            for v, (own, rec) in zip(vocab_cfg, per_sign, strict=True)
        },
        "enrolled_references": {"datasets": a.references, "check": check},
        "features": {"pose_points": list(POSE_POINTS), "face_points": list(FACE_POINTS)},
        "held_out_metrics": evals,
        "encoder_run": {"name": a.run.name, "datasets": run_cfg.get("datasets"), "git_sha": run_cfg.get("git_sha")},
        "parity_max_abs_diff": diff,
        "landmarker": {"file": LANDMARKER_FILE, "sha256": landmarker_sha},
        "credits": CREDITS,
        "created": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }
    (out / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"exported {out} | threshold {threshold} {stats} | score floor {floor} {rejection} | enrolled {check}")


if __name__ == "__main__":
    main()
