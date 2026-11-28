"""Sign clips for the hearing-to-deaf flow: one MSL video per vocabulary sign -> clips/<gloss_id>.mp4.

Spec from CLAUDE_DOCS/llm-integration.md: at most 480p, H.264, 25 fps, no audio, faststart.
python -m ishara.data.clips --vocab configs/vocab-v1.json --out <dir>   (needs ffmpeg on PATH)
"""

import argparse
import csv
import io
import json
import shutil
import subprocess
import tempfile
import zipfile
from pathlib import Path

from ishara.data.msl import ZIP_NAME, norm_gloss
from ishara.data.packed import data_dir

MAX_HEIGHT = 480
FPS = 25
CRF = 28  # visually clean for a single signer on a plain background, about 50 to 150 KB per sign


def video_id_number(row: dict) -> int:
    return int(row["video_ID"].lstrip("v") or 0)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--vocab", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise SystemExit("ffmpeg not found on PATH")
    vocab = json.loads(a.vocab.read_text(encoding="utf-8"))
    a.out.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(data_dir() / "msl" / ZIP_NAME) as z:
        names = z.namelist()
        meta = next(n for n in names if n.lower().endswith("metadata.csv"))
        rows = list(csv.DictReader(io.TextIOWrapper(z.open(meta), encoding="utf-8-sig")))
        videos = {n.replace("\\", "/").rsplit("/", 1)[-1].lower(): n for n in names if n.lower().endswith(".mp4")}
        for v in vocab:
            # The lowest video id is the first occurrence in the dataset: deterministic and reviewable.
            matches = sorted((r for r in rows if norm_gloss(r["text"]) == v["msl_gloss"]), key=video_id_number)
            if not matches:
                raise SystemExit(f"no MSL video for {v['msl_gloss']}")
            src = videos[matches[0]["video_path"].replace("\\", "/").rsplit("/", 1)[-1].lower()]
            with tempfile.TemporaryDirectory() as tmp:
                inp = Path(tmp) / "in.mp4"
                inp.write_bytes(z.read(src))
                dst = a.out / f"{v['gloss_id']}.mp4"
                cmd = [
                    ffmpeg,
                    "-y",
                    "-loglevel",
                    "error",
                    "-i",
                    str(inp),
                    "-an",
                    "-vf",
                    f"scale=-2:'min({MAX_HEIGHT},ih)',fps={FPS}",
                    "-c:v",
                    "libx264",
                    "-preset",
                    "slow",
                    "-crf",
                    str(CRF),
                    "-pix_fmt",
                    "yuv420p",
                    "-movflags",
                    "+faststart",
                    str(dst),
                ]
                subprocess.run(cmd, check=True)
            print(f"{v['gloss_id']:12s} <- {matches[0]['video_ID']:6s} {dst.stat().st_size // 1024} KB", flush=True)


if __name__ == "__main__":
    main()
