"""Portrait phones: MSL test-half videos cropped to a centred 9:16 frame, through the worker's HolisticExtractor.

python -m ishara.eval_portrait --run <run dir> [<run dir> ...] --landmarker <holistic_landmarker.task>
    [--vocab configs/vocab-v1.json]
References: the videos as recorded. Queries: as recorded, cropped to portrait, and cropped to portrait with the
aspect correction undone (what the recogniser saw before feature version 2). 10-sign leave-one-clip-out.
"""

import argparse
import csv
import io
import json
import os
import tempfile
import zipfile
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import torch

from ishara.config import REFERENCE_ASPECT, SEED
from ishara.data.msl import ZIP_NAME, norm_gloss
from ishara.data.packed import MIN_CLIP_FRAMES, Clip, data_dir
from ishara.data.splits import demo_glosses, split_msl
from ishara.eval_robustness import EPISODES, SIGNS, episodes
from ishara.features import FEATURE_DIM, active_span
from ishara.models.encoder import Encoder
from ishara.train import embed

PORTRAIT_ASPECT = 9 / 16


def _extract(zip_path: str, member: str, landmarker: str) -> tuple[str, np.ndarray, np.ndarray, float]:
    """(member, landmarks as recorded, landmarks of the centred portrait crop, crop aspect)."""
    import cv2

    from ishara.features.extract import HolisticExtractor

    with zipfile.ZipFile(zip_path) as z, tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "clip.mp4")
        with open(path, "wb") as f:
            f.write(z.read(member))
        cap = cv2.VideoCapture(path)
        fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
        frames = []
        while True:
            ok, bgr = cap.read()
            if not ok:
                break
            frames.append(cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB))
        cap.release()
    h, w = frames[0].shape[:2]
    crop_w = min(w, round(h * PORTRAIT_ASPECT))
    x0 = (w - crop_w) // 2
    out = []
    for crop in (False, True):
        with HolisticExtractor(landmarker) as extractor:
            out.append(
                np.stack(
                    [
                        extractor(np.ascontiguousarray(f[:, x0 : x0 + crop_w]) if crop else f, int(i * 1000 / fps))
                        for i, f in enumerate(frames)
                    ]
                )
            )
    return member, out[0], out[1], crop_w / h


def trimmed(raw: np.ndarray) -> np.ndarray:
    a, b = active_span(raw)
    return raw[a:b] if b - a >= MIN_CLIP_FRAMES else raw


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", type=Path, nargs="+", required=True, help="encoders scored on one extraction")
    ap.add_argument("--landmarker", type=Path, required=True)
    ap.add_argument("--vocab", type=Path, default=Path(__file__).resolve().parents[2] / "configs" / "vocab-v1.json")
    ap.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 2) - 2))
    a = ap.parse_args()
    test_glosses = {c.label for c in split_msl(demo_glosses(a.vocab)).test}
    zip_path = str(data_dir() / "msl" / ZIP_NAME)
    with zipfile.ZipFile(zip_path) as z:
        names = z.namelist()
        rows = list(
            csv.DictReader(
                io.TextIOWrapper(z.open(next(n for n in names if n.lower().endswith("metadata.csv"))), "utf-8-sig")
            )
        )
    videos = {n.replace("\\", "/").rsplit("/", 1)[-1].lower(): n for n in names if n.lower().endswith(".mp4")}
    todo = {}
    for r in rows:
        gloss = norm_gloss(r["text"])
        member = videos.get(r["video_path"].replace("\\", "/").rsplit("/", 1)[-1].lower())
        if member and len(r["text"].split()) == 1 and gloss in test_glosses:
            todo[member] = gloss
    with ProcessPoolExecutor(a.workers) as ex:
        results = list(ex.map(_extract, [zip_path] * len(todo), list(todo), [str(a.landmarker)] * len(todo)))
    as_recorded, portrait, uncorrected = [], [], []
    for member, raw, crop, crop_aspect in results:
        if len(raw) < MIN_CLIP_FRAMES:
            continue
        undone = crop.copy()
        undone[..., 1] *= crop_aspect / REFERENCE_ASPECT  # back to raw MediaPipe fractions of the portrait frame
        for bucket, r in ((as_recorded, raw), (portrait, crop), (uncorrected, undone)):
            bucket.append(Clip(trimmed(r), todo[member], ""))
    device = "cuda" if torch.cuda.is_available() else "cpu"
    by: dict[str, list[int]] = defaultdict(list)
    for i, c in enumerate(as_recorded):
        by[c.label].append(i)
    conditions = (
        ("as recorded", as_recorded),
        ("portrait crop", portrait),
        ("portrait crop, aspect correction undone", uncorrected),
    )
    for run in a.run:
        model = Encoder(FEATURE_DIM).to(device).eval()
        model.load_state_dict(torch.load(run / "encoder.pt", map_location=device))
        z_ref = embed(model, as_recorded, device)
        results = {}
        for name, queries in conditions:
            top1, top3 = episodes(embed(model, queries, device), z_ref, by, np.random.default_rng(SEED))
            results[name] = {"top1": top1, "top3": top3}
            print(f"{run.name} | {name:42s} top-1 {top1:.1%} top-3 {top3:.1%}", flush=True)
        report = {
            "run": run.name,
            "split": f"MSL test half ({len(as_recorded)} videos), {SIGNS} signs, {EPISODES} episodes, 9:16 crop",
            "results": results,
        }
        (run / "eval-portrait.json").write_text(json.dumps(report, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
