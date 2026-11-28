"""Evaluation splits. Decided once, from fixed seeds, so every report and the export use the same clips.

MSL (signers unidentified):
    - exact duplicate clips are dropped (landmark sequences with cosine above DUPLICATE_COSINE)
    - glosses with one clip: training only
    - glosses with 2+ clips: split by gloss into a calibration half (threshold, model selection) and a test half
      (reported once); the demo vocabulary's measurable signs are always in the test half
Other datasets: VALIDATION_SIGNERS people per dataset are held out for validation curves.
"""

import json
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from ishara.config import SEED
from ishara.data.msl import norm_gloss
from ishara.data.packed import Clip, load_packed
from ishara.features import FEATURE_DIM, features, resample

DUPLICATE_COSINE = 0.995
DUPLICATE_FRAMES = 32
VALIDATION_SIGNERS = {"ksl": 4, "minds": 2, "ufop": 1}
# The vocabulary whose measurable signs were forced into the test half when the split was fixed. Later vocabularies
# do not move clips between halves, so every report and export compares on the same clips.
SPLIT_VOCAB = Path(__file__).resolve().parents[3] / "configs" / "vocab-v1.json"


@dataclass
class MslSplit:
    train: list[Clip]  # one-clip glosses, labels prefixed "msl::" for training
    calib: list[Clip]  # labels are normalised glosses
    test: list[Clip]
    duplicates_dropped: int


def demo_glosses(vocab_path: Path) -> list[str]:
    return [v["msl_gloss"] for v in json.loads(vocab_path.read_text(encoding="utf-8"))]


def split_msl(demo: list[str], seed: int = SEED) -> MslSplit:
    clips = load_packed("msl")
    for c in clips:
        c.label = norm_gloss(c.label.split("::", 1)[1])
    seq = np.stack([features(resample(c.raw, DUPLICATE_FRAMES))[:, : FEATURE_DIM // 2].ravel() for c in clips])
    seq /= np.linalg.norm(seq, axis=1, keepdims=True)
    sim = np.triu(seq @ seq.T, k=1)
    drop = {int(j) for j in np.where(sim > DUPLICATE_COSINE)[1]}
    clips = [c for k, c in enumerate(clips) if k not in drop]
    count: dict[str, int] = defaultdict(int)
    for c in clips:
        count[c.label] += 1
    forced = [g for g in demo if count[g] >= 2]
    others = sorted(g for g, n in count.items() if n >= 2 and g not in forced)
    np.random.default_rng(seed).shuffle(others)
    calib = set(others[: len(others) // 2])
    test = set(others[len(others) // 2 :]) | set(forced)
    train = [Clip(c.raw, "msl::" + c.label, c.signer) for c in clips if count[c.label] == 1]
    return MslSplit(train, [c for c in clips if c.label in calib], [c for c in clips if c.label in test], len(drop))


def split_signers(names: list[str], seed: int = SEED) -> tuple[list[Clip], list[Clip]]:
    """(train, validation) clips; validation holds out whole signers."""
    rng = np.random.default_rng(seed)
    train, val = [], []
    for name in names:
        clips = load_packed(name)
        signers = sorted({c.signer for c in clips})
        n = VALIDATION_SIGNERS.get(name, 0)
        held = set(rng.choice(signers, n, replace=False)) if n else set()
        train += [c for c in clips if c.signer not in held]
        val += [c for c in clips if c.signer in held]
    return train, val
