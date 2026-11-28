"""Evaluation. Every number states its split, vocabulary size and model run.

Unseen-signer few-shot (datasets with signer ids):
    python -m ishara.eval --run <run dir> --test minds [--baselines]
    Enrol each sign from clips of 1 or 3 signers, query with clips of the other signers only.
MoSL (MSL dataset, signers unidentified):
    python -m ishara.eval --run <run dir> --test msl [--baselines] [--vocab configs/vocab-v1.json]
    Leave-one-clip-out on the MSL test half (ishara.data.splits), plus the exact demo vocabulary with its confusions.
    NOT guaranteed held-out signer (known-issues #4).
--baselines adds the same episodes scored by an untrained encoder and by DTW nearest neighbour (ADR-011).
"""

import argparse
import json
from collections import defaultdict
from collections.abc import Callable, Iterator
from functools import partial
from pathlib import Path

import numpy as np
import torch
import torch.nn.functional as F

from ishara import config as C
from ishara.data.packed import Clip, load_packed
from ishara.data.splits import demo_glosses, split_msl
from ishara.features import FEATURE_DIM, features, resample
from ishara.models.dtw import DTW_FRAMES, dtw_scores
from ishara.models.encoder import Encoder
from ishara.train import embed

EPISODES = 200
DTW_EPISODES = 3  # DTW is quadratic in frames and runs on every query x reference pair
DTW_MAX_QUERIES = 200
WAYS = (10, 20, 40)

Episode = tuple[list[list[int]], list[int], np.ndarray]  # enrol clip ids per sign, query clip ids, true sign index
Scorer = Callable[[list[list[int]], list[int]], torch.Tensor]  # -> (queries, signs) similarity


def unseen_signer_episodes(clips: list[Clip], way: int, shots: int, rng) -> Iterator[Episode]:
    by: dict[str, dict[str, list[int]]] = defaultdict(lambda: defaultdict(list))
    for i, c in enumerate(clips):
        by[c.label][c.signer].append(i)
    signers = sorted({c.signer for c in clips})
    for _ in range(EPISODES):
        enrol_signers = sorted(rng.choice(signers, shots, replace=False))
        pool = [g for g in by if all(by[g][s] for s in enrol_signers)]
        if len(pool) < way:
            continue
        cls = list(rng.choice(pool, way, replace=False))
        enrol = [[by[g][s][0] for s in enrol_signers] for g in cls]
        q = [(i, k) for k, g in enumerate(cls) for s, ids in by[g].items() if s not in enrol_signers for i in ids]
        if q:
            yield enrol, [i for i, _ in q], np.array([k for _, k in q])


def leave_one_clip_out_episodes(labels: list[str], way: int, rng) -> Iterator[Episode]:
    by: dict[str, list[int]] = defaultdict(list)
    for i, g in enumerate(labels):
        by[g].append(i)
    multi = [g for g, ids in by.items() if len(ids) >= 2]
    for _ in range(EPISODES):
        cls = rng.choice(multi, min(way, len(multi)), replace=False)
        pairs = [rng.choice(by[g], 2, replace=False) for g in cls]
        yield [[int(a)] for a, _ in pairs], [int(b) for _, b in pairs], np.arange(len(cls))


def prototype_scorer(z: torch.Tensor) -> Scorer:
    def score(enrol: list[list[int]], query: list[int]) -> torch.Tensor:
        protos = F.normalize(torch.stack([z[ids].mean(0) for ids in enrol]), dim=-1)
        return z[query] @ protos.T

    return score


def dtw_scorer(clips: list[Clip], device: str) -> Scorer:
    half = FEATURE_DIM // 2  # positions only; velocities double-count motion under warping
    seqs = torch.stack([torch.from_numpy(features(resample(c.raw, DTW_FRAMES))[:, :half]) for c in clips])

    def score(enrol: list[list[int]], query: list[int]) -> torch.Tensor:
        flat = [i for ids in enrol for i in ids]
        owner = torch.tensor([k for k, ids in enumerate(enrol) for _ in ids])
        sim = dtw_scores(seqs[query], seqs[flat], device)
        return torch.stack([sim[:, owner == k].max(1).values for k in range(len(enrol))], 1)

    return score


def run(episodes: Iterator[Episode], scorer: Scorer, limit: int | None = None, max_queries: int | None = None):
    top1, top3, way = [], [], 0
    for n, (enrol, query, y) in enumerate(episodes):
        if limit is not None and n >= limit:
            break
        query, y = query[:max_queries], y[:max_queries]
        top = scorer(enrol, query).topk(min(C.TOP_K_ALTERNATIVES, len(enrol)), dim=1).indices.numpy()
        top1.append((top[:, 0] == y).mean())
        top3.append((top == y[:, None]).any(1).mean())
        way = len(enrol)
    if not top1:
        return {"episodes": 0}
    return {
        "way": way,
        "episodes": len(top1),
        "top1": round(float(np.mean(top1)), 3),
        "top3": round(float(np.mean(top3)), 3),
        "chance": round(1 / way, 3),
    }


def demo_vocabulary(model: Encoder, msl, demo: list[str], device: str) -> dict:
    """Exhaustive leave-one-clip-out on the exact vocabulary: each clip of a sign with 2+ clips is a query against
    prototypes built from every other vocabulary clip. One-clip signs only act as distractors."""
    clips = [c for c in msl.test + msl.calib if c.label in demo] + [
        c for c in msl.train if c.label.removeprefix("msl::") in demo
    ]
    labels = [c.label.removeprefix("msl::") for c in clips]
    z = embed(model, clips, device)
    right = right3 = 0
    confusions: dict[str, int] = defaultdict(int)
    queries = [i for i, g in enumerate(labels) if labels.count(g) >= 2]
    for i in queries:
        protos = [F.normalize(z[[j for j, h in enumerate(labels) if h == g and j != i]].mean(0), dim=-1) for g in demo]
        top = (z[i] @ torch.stack(protos).T).topk(C.TOP_K_ALTERNATIVES).indices.tolist()
        right += demo[top[0]] == labels[i]
        right3 += labels[i] in [demo[k] for k in top]
        if demo[top[0]] != labels[i]:
            confusions[f"{labels[i]} -> {demo[top[0]]}"] += 1
    return {
        "signs": len(demo),
        "queries": len(queries),
        "top1": round(right / len(queries), 3),
        "top3": round(right3 / len(queries), 3),
        "confusions": dict(sorted(confusions.items(), key=lambda kv: -kv[1])),
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", type=Path, required=True)
    ap.add_argument("--test", required=True)
    ap.add_argument("--seed", type=int, default=C.SEED)
    ap.add_argument("--baselines", action="store_true")
    ap.add_argument("--vocab", type=Path, default=Path(__file__).resolve().parents[2] / "configs" / "vocab-v1.json")
    a = ap.parse_args()
    device = "cuda" if torch.cuda.is_available() else "cpu"
    model = Encoder(FEATURE_DIM).to(device)
    model.load_state_dict(torch.load(a.run / "encoder.pt", map_location=device))
    msl = split_msl(demo_glosses(a.vocab)) if a.test == "msl" else None
    clips = msl.test if msl else load_packed(a.test)
    scorers = {"encoder": prototype_scorer(embed(model, clips, device))}
    if a.baselines:
        torch.manual_seed(a.seed)
        scorers["untrained"] = prototype_scorer(embed(Encoder(FEATURE_DIM).to(device), clips, device))
        scorers["dtw"] = dtw_scorer(clips, device)

    if a.test == "msl":
        labels = [c.label for c in clips]
        split = (
            f"leave-one-clip-out on the MSL test half ({len(set(labels))} glosses, {len(clips)} clips, "
            f"{msl.duplicates_dropped} duplicates dropped); signers unidentified (not guaranteed held-out signer)"
        )
        ways = {f"{w}_signs": w for w in WAYS} | {"all_signs": len(labels)}
        settings = {k: partial(leave_one_clip_out_episodes, labels, w) for k, w in ways.items()}
    else:
        split = "unseen signs (not in training) by unseen signers (never enrolled)"
        n_signs = len({c.label for c in clips})
        settings = {
            f"{min(w, n_signs)}_signs_{shots}_signers": partial(unseen_signer_episodes, clips, min(w, n_signs), shots)
            for w in WAYS
            for shots in (1, 3)
        }

    results: dict = {}
    for key, make in settings.items():
        results[key] = {}
        for name, scorer in scorers.items():
            if name == "dtw":
                results[key][name] = run(make(rng=np.random.default_rng(a.seed)), scorer, DTW_EPISODES, DTW_MAX_QUERIES)
            else:
                results[key][name] = run(make(rng=np.random.default_rng(a.seed)), scorer)
        print(key, json.dumps(results[key]), flush=True)
    if msl:
        results["demo_vocabulary"] = demo_vocabulary(model, msl, demo_glosses(a.vocab), device)
        print("demo_vocabulary", json.dumps(results["demo_vocabulary"], ensure_ascii=False), flush=True)
    report = {"run": a.run.name, "test": a.test, "split": split, "seed": a.seed, "results": results}
    (a.run / f"eval-{a.test}.json").write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
