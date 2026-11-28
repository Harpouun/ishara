"""Evaluation. Every number states its split, vocabulary size and model run.

Unseen-signer few-shot (datasets with signer ids):
    python -m ishara.eval --run <run dir> --test minds
    Enrol each sign from clips of 1 or 3 signers, query with clips of the other signers only.
MoSL (MSL dataset, signers unidentified):
    python -m ishara.eval --run <run dir> --test msl
    Leave-one-clip-out over glosses with 2+ clips. NOT guaranteed held-out signer (known-issues #4).
"""

import argparse
import json
from collections import defaultdict
from pathlib import Path

import numpy as np
import torch
import torch.nn.functional as F

from ishara.data.msl import norm_gloss
from ishara.data.packed import Clip, load_packed
from ishara.features import FEATURE_DIM
from ishara.models.encoder import Encoder
from ishara.train import embed

EPISODES = 200
WAYS = (10, 20, 40)


def _topk(sim: torch.Tensor, y: np.ndarray) -> tuple[float, float]:
    top = sim.topk(min(3, sim.shape[1]), dim=1).indices.numpy()
    return float((top[:, 0] == y).mean()), float((top == y[:, None]).any(1).mean())


def unseen_signer(z: torch.Tensor, clips: list[Clip], way: int, shots: int, rng) -> dict:
    by: dict[str, dict[str, list[int]]] = defaultdict(lambda: defaultdict(list))
    for i, c in enumerate(clips):
        by[c.label][c.signer].append(i)
    signers = sorted({c.signer for c in clips})
    scores = []
    for _ in range(EPISODES):
        enrol_signers = set(rng.choice(signers, shots, replace=False))
        pool = [g for g in by if all(by[g][s] for s in enrol_signers)]
        if len(pool) < way:
            continue
        cls = list(rng.choice(pool, way, replace=False))
        enrol = [z[[by[g][s][0] for s in sorted(enrol_signers)]].mean(0) for g in cls]
        protos = F.normalize(torch.stack(enrol), dim=-1)
        q = [(i, k) for k, g in enumerate(cls) for s, ids in by[g].items() if s not in enrol_signers for i in ids]
        if q:
            scores.append(_topk(z[[i for i, _ in q]] @ protos.T, np.array([k for _, k in q])))
    if not scores:
        return {"episodes": 0}
    return {
        "episodes": len(scores),
        "top1": round(float(np.mean([s[0] for s in scores])), 3),
        "top3": round(float(np.mean([s[1] for s in scores])), 3),
    }


def leave_one_clip_out(z: torch.Tensor, labels: list[str], way: int, rng) -> dict:
    by: dict[str, list[int]] = defaultdict(list)
    for i, g in enumerate(labels):
        by[g].append(i)
    multi = [g for g, ids in by.items() if len(ids) >= 2]
    way = min(way, len(multi))
    scores = []
    for _ in range(EPISODES):
        cls = rng.choice(multi, way, replace=False)
        enrol, query = zip(*[rng.choice(by[g], 2, replace=False) for g in cls], strict=True)
        scores.append(_topk(z[list(query)] @ z[list(enrol)].T, np.arange(way)))
    return {
        "way": way,
        "eligible_glosses": len(multi),
        "top1": round(float(np.mean([s[0] for s in scores])), 3),
        "top3": round(float(np.mean([s[1] for s in scores])), 3),
        "chance": round(1 / way, 3),
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", type=Path, required=True)
    ap.add_argument("--test", required=True)
    ap.add_argument("--seed", type=int, default=0)
    a = ap.parse_args()
    device = "cuda" if torch.cuda.is_available() else "cpu"
    model = Encoder(FEATURE_DIM).to(device)
    model.load_state_dict(torch.load(a.run / "encoder.pt", map_location=device))
    clips = load_packed(a.test)
    z = embed(model, clips, device)
    report: dict = {"run": a.run.name, "test": a.test, "results": {}}
    if a.test == "msl":
        labels = [norm_gloss(c.label.split("::", 1)[1]) for c in clips]
        report["split"] = "leave-one-clip-out, signers unidentified (not guaranteed held-out signer)"
        for way in WAYS + (10**6,):
            r = leave_one_clip_out(z, labels, way, np.random.default_rng(a.seed))
            report["results"][f"{r['way']}_way"] = r
    else:
        report["split"] = "unseen signs (not in training) by unseen signers (never enrolled)"
        for way in WAYS:
            way_n = min(way, len({c.label for c in clips}))
            for shots in (1, 3):
                r = unseen_signer(z, clips, way_n, shots, np.random.default_rng(a.seed))
                report["results"][f"{way_n}_way_{shots}_signers"] = r
    print(json.dumps(report, ensure_ascii=False, indent=1))
    (a.run / f"eval-{a.test}.json").write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
