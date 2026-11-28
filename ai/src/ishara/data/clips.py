"""Sign clips for the hearing-to-deaf flow: one video per vocabulary sign -> clips/<gloss_id>.mp4.

The MSL video for signs with an "msl_gloss"; for a "karsl_sign", the first KArSL repetition drawn as a skeleton (only
landmarks are published); otherwise the first enrolled repetition (ishara.data.references), cut from the recording.
Spec from CLAUDE_DOCS/llm-integration.md: at most 480p, H.264, 25 fps, no audio, faststart.
python -m ishara.data.clips --vocab configs/vocab-v2.json --out <dir> [--karsl-poses <dir>]
    [--references <name> --videos <dir>]
(needs ffmpeg on PATH)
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
CUT_MARGIN_S = 0.3  # kept before and after an enrolled repetition so the sign does not start mid-movement


def video_id_number(row: dict) -> int:
    return int(row["video_ID"].lstrip("v") or 0)


def encode(ffmpeg: str, src: Path, dst: Path, start_s: float | None = None, end_s: float | None = None) -> None:
    cut = [] if start_s is None else ["-ss", f"{max(0.0, start_s):.3f}", "-to", f"{end_s:.3f}"]
    cmd = [ffmpeg, "-y", "-loglevel", "error", *cut, "-i", str(src), "-an"]
    cmd += ["-vf", f"scale=-2:'min({MAX_HEIGHT},ih)',fps={FPS}", "-c:v", "libx264", "-preset", "slow"]
    cmd += ["-crf", str(CRF), "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(dst)]
    subprocess.run(cmd, check=True)


def skeleton_video(pose_path: Path, dst: Path) -> None:
    """Draw one KArSL repetition (pose-format file) as a skeleton on white, at the source frame rate."""
    import cv2
    from pose_format import Pose
    from pose_format.pose_visualizer import PoseVisualizer

    pose = Pose.read(pose_path.read_bytes())
    frames = list(PoseVisualizer(pose, thickness=3).draw(background_color=(255, 255, 255)))
    height, width = frames[0].shape[:2]
    writer = cv2.VideoWriter(str(dst), cv2.VideoWriter_fourcc(*"MJPG"), float(pose.body.fps), (width, height))
    for frame in frames:
        writer.write(frame)
    writer.release()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--vocab", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--references", help="packed enrolled clips, for signs without an MSL video")
    ap.add_argument("--videos", type=Path, help="the recordings ishara.data.references read")
    ap.add_argument("--karsl-poses", type=Path, help="the .pose files ishara.data.karsl read")
    a = ap.parse_args()
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise SystemExit("ffmpeg not found on PATH")
    vocab = json.loads(a.vocab.read_text(encoding="utf-8"))
    enrolled = []
    if a.references:
        if not a.videos:
            raise SystemExit("--references needs --videos")
        enrolled = json.loads((data_dir() / "packed" / f"{a.references}.json").read_text(encoding="utf-8"))
    a.out.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(data_dir() / "msl" / ZIP_NAME) as z:
        names = z.namelist()
        meta = next(n for n in names if n.lower().endswith("metadata.csv"))
        rows = list(csv.DictReader(io.TextIOWrapper(z.open(meta), encoding="utf-8-sig")))
        videos = {n.replace("\\", "/").rsplit("/", 1)[-1].lower(): n for n in names if n.lower().endswith(".mp4")}
        for v in vocab:
            dst = a.out / f"{v['gloss_id']}.mp4"
            if v.get("msl_gloss"):
                # The lowest video id is the first occurrence in the dataset: deterministic and reviewable.
                matches = sorted((r for r in rows if norm_gloss(r["text"]) == v["msl_gloss"]), key=video_id_number)
                if not matches:
                    raise SystemExit(f"no MSL video for {v['msl_gloss']}")
                src = videos[matches[0]["video_path"].replace("\\", "/").rsplit("/", 1)[-1].lower()]
                with tempfile.TemporaryDirectory() as tmp:
                    inp = Path(tmp) / "in.mp4"
                    inp.write_bytes(z.read(src))
                    encode(ffmpeg, inp, dst)
                source = matches[0]["video_ID"]
            elif "karsl_sign" in v:
                if not a.karsl_poses:
                    raise SystemExit(f"{v['gloss_id']} is a KArSL sign: pass --karsl-poses")
                pattern = f"sign_{int(v['karsl_sign']):04d}_s1_*_001.pose"
                pose_path = next(a.karsl_poses.rglob(pattern), None)
                if pose_path is None:
                    raise SystemExit(f"no {pattern} under {a.karsl_poses}")
                with tempfile.TemporaryDirectory() as tmp:
                    drawn = Path(tmp) / "skeleton.avi"
                    skeleton_video(pose_path, drawn)
                    encode(ffmpeg, drawn, dst)
                source = pose_path.name
            else:
                rep = next((m for m in enrolled if m["label"] == v["gloss_id"]), None)
                if rep is None:
                    raise SystemExit(f"{v['gloss_id']} has no MSL video and no enrolled repetition")
                encode(ffmpeg, a.videos / rep["video"], dst, rep["start_s"] - CUT_MARGIN_S, rep["end_s"] + CUT_MARGIN_S)
                source = rep["video"]
            print(f"{v['gloss_id']:12s} <- {source} {dst.stat().st_size // 1024} KB", flush=True)


if __name__ == "__main__":
    main()
