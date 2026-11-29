"""How the encoder holds up to what phones send: lower frame rate and rotation (portrait framing: eval_portrait).

python -m ishara.eval_robustness --run <run dir> [--vocab configs/vocab-v1.json]
MSL test half, 10-sign leave-one-clip-out; conditions applied to query clips only, references stay as recorded.
"""

import argparse
import json
from collections import defaultdict
from pathlib import Path

import numpy as np
import torch

from ishara.config import SEED
from ishara.data.packed import Clip
from ishara.data.splits import demo_glosses, split_msl
from ishara.features import FEATURE_DIM
from ishara.models.encoder import Encoder
from ishara.train import embed

MSL_FPS = 25.0
SIGNS = 10
EPISODES = 300


def at_fps(raw: np.ndarray, fps: float) -> np.ndarray:
    idx = np.round(np.arange(0, len(raw), MSL_FPS / fps)).astype(int)
    return raw[idx[idx < len(raw)]]


def rotated(raw: np.ndarray, deg: float) -> np.ndarray:
    r = raw.copy()
    a = np.deg2rad(deg)
    r[..., :2] = (r[..., :2] - 0.5) @ np.array([[np.cos(a), -np.sin(a)], [np.sin(a), np.cos(a)]]).T + 0.5
    return r


CONDITIONS = {
    "as recorded (25 fps)": lambda r: r,
    "20 fps": lambda r: at_fps(r, 20),
    "15 fps": lambda r: at_fps(r, 15),
    "10 fps": lambda r: at_fps(r, 10),
    "rotated 10 deg": lambda r: rotated(r, 10),
    "rotated 30 deg": lambda r: rotated(r, 30),
    "rotated 90 deg": lambda r: rotated(r, 90),
}


def episodes(z_q: torch.Tensor, z_ref: torch.Tensor, by: dict[str, list[int]], rng) -> tuple[float, float]:
    """Mean (top-1, top-3) over EPISODES rounds of SIGNS signs: enrol one clip per sign from z_ref, query another
    clip of the same sign from z_q (same clip order in both)."""
    glosses = [g for g, ids in by.items() if len(ids) >= 2]
    t1, t3 = [], []
    for _ in range(EPISODES):
        cls = rng.choice(glosses, SIGNS, replace=False)
        enrol, query = zip(*[rng.choice(by[g], 2, replace=False) for g in cls], strict=True)
        top = (z_q[list(query)] @ z_ref[list(enrol)].T).topk(3, 1).indices.numpy()
        t1.append((top[:, 0] == np.arange(SIGNS)).mean())
        t3.append((top == np.arange(SIGNS)[:, None]).any(1).mean())
    return round(float(np.mean(t1)), 3), round(float(np.mean(t3)), 3)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", type=Path, required=True)
    ap.add_argument("--vocab", type=Path, default=Path(__file__).resolve().parents[2] / "configs" / "vocab-v1.json")
    a = ap.parse_args()
    device = "cuda" if torch.cuda.is_available() else "cpu"
    model = Encoder(FEATURE_DIM).to(device).eval()
    model.load_state_dict(torch.load(a.run / "encoder.pt", map_location=device))
    test = split_msl(demo_glosses(a.vocab)).test
    by: dict[str, list[int]] = defaultdict(list)
    for i, c in enumerate(test):
        by[c.label].append(i)
    z_ref = embed(model, test, device)
    results = {}
    for name, transform in CONDITIONS.items():
        z_q = embed(model, [Clip(transform(c.raw), c.label, c.signer) for c in test], device)
        top1, top3 = episodes(z_q, z_ref, by, np.random.default_rng(SEED))
        results[name] = {"top1": top1, "top3": top3}
        print(f"{name:50s} {results[name]}", flush=True)
    report = {"run": a.run.name, "split": "MSL test half, 10 signs, query clips degraded", "results": results}
    (a.run / "eval-robustness.json").write_text(json.dumps(report, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
