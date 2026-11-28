"""Train the sign encoder. MoSL is never trained on by default; it is enrolled as reference clips at export.

python -m ishara.train --config configs/encoder-all.yaml
Writes <AI_RUNS_DIR>/<config name>-<time>/{encoder.pt, config.json}.
"""

import argparse
import json
import os
import subprocess
import time
from pathlib import Path

import numpy as np
import torch
import torch.nn.functional as F
import yaml

from ishara import config as C
from ishara.data.augment import augment
from ishara.data.msl import norm_gloss
from ishara.data.packed import Clip, load_packed
from ishara.features import FEATURE_DIM, __feature_version__, features, resample
from ishara.models.encoder import CosFace, Encoder

LOG_EVERY = 200


def batch_inputs(clips: list[Clip], rng: np.random.Generator | None = None) -> tuple[torch.Tensor, torch.Tensor]:
    xs = np.zeros((len(clips), C.WINDOW_FRAMES, FEATURE_DIM), np.float32)
    ms = np.zeros((len(clips), C.WINDOW_FRAMES), bool)
    for i, clip in enumerate(clips):
        raw = clip.raw
        if rng is not None:
            raw = augment(raw, rng)
            n = int(np.clip(round(len(raw) * rng.uniform(*C.AUG_SPEED)), C.MIN_SIGN_FRAMES, C.WINDOW_FRAMES))
        else:
            n = min(len(raw), C.WINDOW_FRAMES)
        xs[i, :n] = features(resample(raw, n))
        ms[i, :n] = True
    return torch.from_numpy(xs), torch.from_numpy(ms)


@torch.no_grad()
def embed(model: Encoder, clips: list[Clip], device: str, batch: int = 256) -> torch.Tensor:
    model.eval()
    out = []
    for i in range(0, len(clips), batch):
        x, m = batch_inputs(clips[i : i + batch])
        out.append(model(x.to(device), m.to(device)).cpu())
    return torch.cat(out)


def train_encoder(clips: list[Clip], device: str, epochs: int, seed: int) -> Encoder:
    rng = np.random.default_rng(seed)
    torch.manual_seed(seed)
    classes = sorted({c.label for c in clips})
    y_all = np.array([classes.index(c.label) for c in clips])
    model = Encoder(FEATURE_DIM).to(device)
    head = CosFace(C.EMBEDDING_DIM, len(classes)).to(device)
    params = list(model.parameters()) + list(head.parameters())
    steps = epochs * max(1, len(clips) // C.TRAIN_BATCH)
    opt = torch.optim.AdamW(params, lr=C.TRAIN_LR, weight_decay=C.TRAIN_WEIGHT_DECAY)
    sched = torch.optim.lr_scheduler.OneCycleLR(opt, C.TRAIN_LR, total_steps=steps)
    print(f"train: {len(clips)} clips, {len(classes)} classes, {steps} steps", flush=True)
    t0 = time.time()
    for step in range(steps):
        model.train()
        idx = rng.integers(0, len(clips), C.TRAIN_BATCH)
        x, m = batch_inputs([clips[i] for i in idx], rng)
        y = torch.from_numpy(y_all[idx]).to(device)
        loss = F.cross_entropy(head(model(x.to(device), m.to(device)), y), y, label_smoothing=C.TRAIN_LABEL_SMOOTHING)
        opt.zero_grad()
        loss.backward()
        torch.nn.utils.clip_grad_norm_(params, C.TRAIN_GRAD_CLIP)
        opt.step()
        sched.step()
        if step % LOG_EVERY == 0 or step == steps - 1:
            print(f"  step {step}/{steps} loss {loss.item():.3f} {time.time() - t0:.0f}s", flush=True)
    return model


def git_sha() -> str:
    try:
        return subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True, check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return "unknown"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", type=Path, required=True)
    a = ap.parse_args()
    cfg = yaml.safe_load(a.config.read_text(encoding="utf-8"))
    device = "cuda" if torch.cuda.is_available() else "cpu"
    clips = [c for name in cfg["datasets"] for c in load_packed(name)]
    if cfg.get("msl_single_clip_glosses"):
        msl = load_packed("msl")
        for c in msl:
            c.label = "msl::" + norm_gloss(c.label.split("::", 1)[1])
        counts: dict[str, int] = {}
        for c in msl:
            counts[c.label] = counts.get(c.label, 0) + 1
        clips += [c for c in msl if counts[c.label] == 1]  # glosses with 2+ clips stay unseen for evaluation
    seed = cfg.get("seed", C.SEED)
    epochs = cfg.get("epochs", C.TRAIN_EPOCHS)
    t0 = time.time()
    model = train_encoder(clips, device, epochs, seed)
    runs = Path(os.environ.get("AI_RUNS_DIR", "runs"))
    run = runs / f"{a.config.stem}-{time.strftime('%Y%m%d-%H%M%S')}"
    run.mkdir(parents=True, exist_ok=True)
    torch.save(model.state_dict(), run / "encoder.pt")
    meta = cfg | {
        "feature_version": __feature_version__,
        "feature_dim": FEATURE_DIM,
        "train_clips": len(clips),
        "train_classes": len({c.label for c in clips}),
        "train_signers": len({c.signer for c in clips}),
        "device": device,
        "train_seconds": round(time.time() - t0),
        "git_sha": git_sha(),
    }
    (run / "config.json").write_text(json.dumps(meta, indent=1), encoding="utf-8")
    print("saved", run, flush=True)


if __name__ == "__main__":
    main()
