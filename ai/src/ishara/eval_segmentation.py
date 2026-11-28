"""Does the shipped pause segmenter separate signs? Chains real clips of an unseen signer, with and without a
hands-down pause between signs, through ishara.segment.PauseSegmenter and scores the decoded sign sequence.

python -m ishara.eval_segmentation --run <run dir> --test minds
Use an encoder that never trained on --test (for minds: configs trained on ksl, ufop, include50 only).
"""

import argparse
import json
from pathlib import Path

import numpy as np
import torch
import torch.nn.functional as F

from ishara import config as C
from ishara.data.packed import Clip, load_packed
from ishara.features import FEATURE_DIM
from ishara.features.layout import (
    LEFT_HAND_START,
    POSE_LEFT_SHOULDER,
    POSE_LEFT_WRIST,
    POSE_RIGHT_SHOULDER,
    POSE_RIGHT_WRIST,
)
from ishara.models.encoder import Encoder
from ishara.segment import PauseSegmenter, Sign
from ishara.train import embed

TRIALS = 300
SIGNS_PER_SEQUENCE = (2, 4)
ENROL_CLIPS = 3
STREAM_FPS = 30.0
GAPS = (0, round(C.REST_S * STREAM_FPS) + 2)  # no pause / a ~0.33 s hands-down pause, in frames
LEAD_IN_FRAMES = 10
REST_WRIST_DROP = 2.0  # shoulder widths below the shoulders: clearly hands down


def rest_frames(edge: np.ndarray, n: int) -> np.ndarray:
    """Hands lowered: body held from an edge frame, hand models empty, pose wrists below the rest line."""
    r = np.repeat(edge[None], n, 0).copy()
    r[:, LEFT_HAND_START:] = np.nan
    shoulder_y = np.nanmean(edge[[POSE_LEFT_SHOULDER, POSE_RIGHT_SHOULDER], 1])
    width = abs(edge[POSE_LEFT_SHOULDER, 0] - edge[POSE_RIGHT_SHOULDER, 0])
    r[:, [POSE_LEFT_WRIST, POSE_RIGHT_WRIST], 1] = shoulder_y + REST_WRIST_DROP * width
    return r


def edit_distance(a: list[int], b: list[int]) -> int:
    d = list(range(len(b) + 1))
    for i in range(1, len(a) + 1):
        prev, d[0] = d[0], i
        for j in range(1, len(b) + 1):
            cur = min(d[j] + 1, d[j - 1] + 1, prev + (a[i - 1] != b[j - 1]))
            prev, d[j] = d[j], cur
    return d[-1]


def decode(model: Encoder, protos: torch.Tensor, seq: np.ndarray, device: str) -> list[int]:
    seg, signs = PauseSegmenter(), []
    for i, raw in enumerate(seq):
        signs += [e for e in seg.push(raw, i / STREAM_FPS) if isinstance(e, Sign)]
    if not signs:
        return []
    z = embed(model, [Clip(s.raw, "", "") for s in signs], device)
    return (z @ protos.T).argmax(1).tolist()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", type=Path, required=True)
    ap.add_argument("--test", required=True)
    ap.add_argument("--seed", type=int, default=C.SEED)
    a = ap.parse_args()
    device = "cuda" if torch.cuda.is_available() else "cpu"
    model = Encoder(FEATURE_DIM).to(device).eval()
    model.load_state_dict(torch.load(a.run / "encoder.pt", map_location=device))
    clips = load_packed(a.test)
    classes = sorted({c.label for c in clips})
    signers = sorted({c.signer for c in clips})
    by = {(c.label, c.signer): [] for c in clips}
    for c in clips:
        by[(c.label, c.signer)].append(c)
    rng = np.random.default_rng(a.seed)
    results = {}
    for gap in GAPS:
        errors = total = exact = right_count = 0
        for _ in range(TRIALS):
            enrol_s, query_s = rng.choice(signers, 2, replace=False)
            protos = []
            for g in classes:
                pool = by.get((g, enrol_s), [])
                pick = [pool[i] for i in rng.choice(len(pool), min(ENROL_CLIPS, len(pool)), replace=False)]
                protos.append(F.normalize(embed(model, pick, device).mean(0), dim=-1))
            truth = [
                int(t)
                for t in rng.choice(len(classes), rng.integers(*SIGNS_PER_SEQUENCE, endpoint=True), replace=False)
            ]
            parts = []
            for t in truth:
                pool = by[(classes[t], query_s)]
                clip = pool[rng.integers(len(pool))].raw
                parts.append(rest_frames(clip[0], LEAD_IN_FRAMES if not parts else gap))
                parts.append(clip)
            parts.append(rest_frames(parts[-1][-1], int(C.MESSAGE_END_S * STREAM_FPS) + 2))
            pred = decode(model, torch.stack(protos), np.concatenate(parts), device)
            errors += edit_distance(pred, truth)
            total += len(truth)
            exact += pred == truth
            right_count += len(pred) == len(truth)
        results[f"pause_{gap}_frames"] = {
            "sign_error_rate": round(errors / total, 3),
            "exact_sequence": round(exact / TRIALS, 3),
            "right_number_of_signs": round(right_count / TRIALS, 3),
            "trials": TRIALS,
        }
        print(gap, json.dumps(results[f"pause_{gap}_frames"]), flush=True)
    report = {
        "run": a.run.name,
        "test": a.test,
        "segmenter": "ishara.segment.PauseSegmenter",
        "seed": a.seed,
        "split": "enrol signer and query signer differ; encoder must not have trained on the test dataset",
        "results": results,
    }
    (a.run / f"eval-segmentation-{a.test}.json").write_text(json.dumps(report, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
