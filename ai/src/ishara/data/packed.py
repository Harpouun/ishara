"""Packed landmark datasets: <AI_DATA_DIR>/packed/<name>.npz (frames (N, K, 3) float16, offsets) + <name>.json."""

import json
import os
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from ishara.features import active_span

MIN_CLIP_FRAMES = 4
LABEL_KEYS = ("class_id", "sign_id", "label", "sign", "category")
SIGNER_KEYS = ("signer_id", "interpreter", "participant_id", "person", "signer")


@dataclass
class Clip:
    raw: np.ndarray  # (T, K, 3) float32, trimmed to the frames where a hand is visible
    label: str  # "<dataset>::<label>"
    signer: str  # "<dataset>::<signer>", empty signer when the source does not identify people


def data_dir() -> Path:
    path = os.environ.get("AI_DATA_DIR")
    if not path:
        raise RuntimeError("AI_DATA_DIR is not set (see CLAUDE_DOCS/env-vars.md)")
    return Path(path)


def save_packed(out_dir: Path, name: str, clips: list[np.ndarray], metas: list[dict]) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    offsets = np.cumsum([0] + [len(c) for c in clips])
    np.savez(out_dir / f"{name}.npz", frames=np.concatenate(clips).astype(np.float16), offsets=offsets)
    (out_dir / f"{name}.json").write_text(json.dumps(metas, ensure_ascii=False), encoding="utf-8")


def load_packed(name: str, root: Path | None = None) -> list[Clip]:
    root = (root or data_dir()) / "packed"
    z = np.load(root / f"{name}.npz")
    metas = json.loads((root / f"{name}.json").read_text(encoding="utf-8"))
    frames, offsets = z["frames"], z["offsets"]
    clips = []
    for i, m in enumerate(metas):
        raw = frames[offsets[i] : offsets[i + 1]].astype(np.float32)
        if len(raw) < MIN_CLIP_FRAMES:
            continue
        a, b = active_span(raw)
        if b - a >= MIN_CLIP_FRAMES:
            raw = raw[a:b]
        label = next(m[k] for k in LABEL_KEYS if m.get(k))
        signer = next((m[k] for k in SIGNER_KEYS if m.get(k)), "")
        clips.append(Clip(raw, f"{name}::{label}", f"{name}::{signer}"))
    return clips
