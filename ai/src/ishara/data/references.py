"""Enrolled reference clips: a signer records each vocabulary sign and live signs are compared against them.

Videos: <videos>/<gloss_id>/*.mp4 (or .mov, .webm), each holding one or more repetitions of that sign separated by
lowering the hands, the same pause rule as live use. Every repetition the PauseSegmenter finds becomes one reference
clip, extracted by the worker's HolisticExtractor. Videos stay where they are; only landmarks are written, to
<AI_DATA_DIR>/packed/<name>.npz. The signer must have agreed to be recorded for this purpose.

python -m ishara.data.references --videos <dir> --name refs-demo --signer <id> --landmarker <holistic_landmarker.task>
"""

import argparse
import os
import re
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

from ishara.config import MESSAGE_END_S
from ishara.data.packed import MIN_CLIP_FRAMES, data_dir, save_packed
from ishara.features.layout import K
from ishara.segment import PauseSegmenter, Sign

GLOSS_ID = re.compile(r"^[a-z0-9_]{1,48}$")  # contracts/openapi.json GlossId
VIDEO_SUFFIXES = {".mp4", ".mov", ".webm", ".mkv"}
MIN_REFERENCES = 3  # fewer repetitions per sign and one odd repetition dominates its prototype


def repetitions(raws: np.ndarray, fps: float) -> list[Sign]:
    """Split one recording (T, K, 3) into the signs the live PauseSegmenter would see. Empty frames are appended so
    a sign still raised when the recording stops is closed rather than lost."""
    segmenter = PauseSegmenter()
    tail = np.full((int(np.ceil(MESSAGE_END_S * fps)) + 1, K, 3), np.nan, np.float32)
    signs = []
    for i, raw in enumerate(np.concatenate([raws, tail]) if len(raws) else tail):
        signs += [e for e in segmenter.push(raw, i / fps) if isinstance(e, Sign) and len(e.raw) >= MIN_CLIP_FRAMES]
    return signs


def _extract(video: str, landmarker: str) -> tuple[str, float, np.ndarray]:
    import cv2

    from ishara.features.extract import HolisticExtractor

    cap = cv2.VideoCapture(video)
    if not cap.isOpened():
        raise SystemExit(f"cannot open {video}")
    fps = cap.get(cv2.CAP_PROP_FPS)
    if not fps or fps <= 0:
        raise SystemExit(f"{video} reports no frame rate")
    frames = []
    with HolisticExtractor(landmarker) as extractor:
        while True:
            ok, bgr = cap.read()
            if not ok:
                break
            frames.append(extractor(cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB), int(len(frames) * 1000 / fps)))
    cap.release()
    return video, fps, np.stack(frames) if frames else np.zeros((0, K, 3), np.float32)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--videos", type=Path, required=True, help="<videos>/<gloss_id>/*.mp4")
    ap.add_argument("--name", required=True, help="packed dataset name, e.g. refs-demo")
    ap.add_argument("--signer", required=True, help="pseudonymous signer id stored with each clip, e.g. demo-1")
    ap.add_argument("--landmarker", type=Path, required=True)
    ap.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 2) - 2))
    a = ap.parse_args()
    if not GLOSS_ID.match(a.name.replace("-", "_")):
        raise SystemExit(f"--name must be lowercase letters, digits, - or _, got {a.name!r}")
    jobs = []
    for gloss_dir in sorted(p for p in a.videos.iterdir() if p.is_dir()):
        if not GLOSS_ID.match(gloss_dir.name):
            raise SystemExit(f"folder {gloss_dir.name!r} is not a gloss_id (lowercase letters, digits, _)")
        jobs += [(gloss_dir.name, v) for v in sorted(gloss_dir.iterdir()) if v.suffix.lower() in VIDEO_SUFFIXES]
    if not jobs:
        raise SystemExit(f"no videos under {a.videos}/<gloss_id>/")
    clips, metas = [], []
    with ProcessPoolExecutor(a.workers) as ex:
        results = ex.map(_extract, [str(v) for _, v in jobs], [str(a.landmarker)] * len(jobs))
        for (gloss_id, video), (_, fps, raws) in zip(jobs, results, strict=True):
            for sign in repetitions(raws, fps):
                clips.append(sign.raw)
                metas.append(
                    {
                        "label": gloss_id,
                        "signer_id": a.signer,
                        "video": f"{gloss_id}/{video.name}",
                        "start_s": round(sign.start_s, 3),
                        "end_s": round(sign.end_s, 3),
                        "fps": fps,
                    }
                )
    if not clips:
        raise SystemExit("no repetitions found: lower the hands fully between repetitions and keep the body in view")
    save_packed(data_dir() / "packed", a.name, clips, metas)
    counts = Counter(m["label"] for m in metas)
    for gloss_id in sorted({g for g, _ in jobs}):
        flag = "" if counts[gloss_id] >= MIN_REFERENCES else f"  <- fewer than {MIN_REFERENCES}, record more"
        print(f"{gloss_id:14s} {counts[gloss_id]} repetitions{flag}", flush=True)


if __name__ == "__main__":
    main()
