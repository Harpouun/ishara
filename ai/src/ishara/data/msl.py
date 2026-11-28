"""MSL dataset (Maarouf et al. 2025, Mendeley 85hhbtykrp v1, MSL-DataSet.zip) -> packed raw landmarks.

Only single-word clips are extracted. Videos are read from the zip into a temporary file per clip and deleted;
the dataset's own .npy keypoints are not used (no face points, different extractor).
python -m ishara.data.msl --model <holistic_landmarker.task> [--workers 12]
"""

import argparse
import csv
import io
import os
import re
import tempfile
import zipfile
from concurrent.futures import ProcessPoolExecutor, as_completed

import numpy as np

from ishara.config import MAX_SEGMENT_FRAMES
from ishara.data.packed import data_dir, save_packed
from ishara.features.layout import K

ZIP_NAME = "MSL-DataSet.zip"
DIACRITICS = re.compile(r"[ؐ-ًؚ-ٰٟۖ-ۭـ]")
DEFAULT_FPS = 30.0


def norm_gloss(text: str) -> str:
    """Spelling variants of one sign (diacritics, hamza forms, alif maqsura, article) map to one gloss."""
    g = re.sub(r"\s+", " ", DIACRITICS.sub("", text or "")).strip()
    g = re.sub("[أإآ]", "ا", g).replace("ى", "ي")
    return g[2:] if g.startswith("ال") and len(g) > 3 else g


def _extract(zip_path: str, member: str, model: str) -> tuple[str, float, np.ndarray]:
    import cv2

    from ishara.features.extract import HolisticExtractor

    with zipfile.ZipFile(zip_path) as z, tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "clip.mp4")
        with open(path, "wb") as f:
            f.write(z.read(member))
        cap = cv2.VideoCapture(path)
        fps = cap.get(cv2.CAP_PROP_FPS) or DEFAULT_FPS
        frames = []
        with HolisticExtractor(model) as extractor:
            while len(frames) < MAX_SEGMENT_FRAMES:
                ok, bgr = cap.read()
                if not ok:
                    break
                frames.append(extractor(cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB), int(len(frames) * 1000 / fps)))
        cap.release()
    return member, fps, np.stack(frames) if frames else np.zeros((0, K, 3), np.float32)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True, help="MediaPipe holistic_landmarker.task")
    ap.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 2) - 2))
    a = ap.parse_args()
    zip_path = str(data_dir() / "msl" / ZIP_NAME)
    with zipfile.ZipFile(zip_path) as z:
        names = z.namelist()
        meta_name = next(n for n in names if n.lower().endswith("metadata.csv"))
        rows = list(csv.DictReader(io.TextIOWrapper(z.open(meta_name), encoding="utf-8-sig")))
    videos = {n.replace("\\", "/").rsplit("/", 1)[-1].lower(): n for n in names if n.lower().endswith(".mp4")}
    todo = {}
    for r in rows:
        text = re.sub(r"\s+", " ", DIACRITICS.sub("", r["text"])).strip()
        member = videos.get(r["video_path"].replace("\\", "/").rsplit("/", 1)[-1].lower())
        if member and len(text.split()) == 1:
            todo[member] = (r["video_ID"], text)
    print(f"{len(rows)} clips, {len(todo)} single-word clips", flush=True)
    clips, metas = [], []
    with ProcessPoolExecutor(a.workers) as ex:
        futures = [ex.submit(_extract, zip_path, m, a.model) for m in todo]
        for done, fut in enumerate(as_completed(futures), 1):
            member, fps, raw = fut.result()
            if len(raw) >= 4:
                vid, text = todo[member]
                clips.append(raw)
                metas.append({"video_id": vid, "label": text, "signer_id": "", "fps": fps, "frames": len(raw)})
            if done % 100 == 0:
                print(f"  {done}/{len(futures)}", flush=True)
    save_packed(data_dir() / "packed", "msl", clips, metas)
    print(f"msl: {len(clips)} clips", flush=True)


if __name__ == "__main__":
    main()
