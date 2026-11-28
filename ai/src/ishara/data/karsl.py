"""KArSL reference clips (Arabic Sign Language, 3 signers) for vocabulary signs MSL lacks: pain, fever, numbers.

Source: the MediaPipe Holistic landmarks of KArSL-502 (Sidig et al., ACM TALLIP 2021) published on Kaggle as
tfmohamedyahia/kars502-pose-75 (CC BY-SA 4.0), one pose-format file per repetition, sign_<id>_s<signer>_sess<n>_<rep>.
Download the repetitions you need with the Kaggle CLI, then:
python -m ishara.data.karsl --poses <dir of .pose files>      -> <AI_DATA_DIR>/packed/karsl.npz, labels = KArSL sign id

The files store coordinates on a 1000x1000 grid, so the source frame's shape is lost. It is recovered from body
proportions: the vertical nose-to-shoulders distance over the shoulder width is matched to the MSL clips, which are
already in REFERENCE_ASPECT frame units (ishara.features.extract.to_reference_aspect).
"""

import argparse
import re
from pathlib import Path

import numpy as np

from ishara.data.packed import MIN_CLIP_FRAMES, data_dir, load_packed, save_packed
from ishara.features.layout import (
    FACE_POINTS,
    FACE_START,
    HAND_POINTS,
    LEFT_HAND_START,
    POSE_LEFT_SHOULDER,
    POSE_POINTS,
    POSE_RIGHT_SHOULDER,
    RIGHT_HAND_START,
    K,
)

FILE = re.compile(r"sign_(\d{4})_s(\d+)_sess\d+_(\d{3})\.pose$")
POSE_NOSE = 0
# pose-format Holistic component order: pose 33, face 468, left hand 21, right hand 21
HOLISTIC_FACE, HOLISTIC_LEFT, HOLISTIC_RIGHT = 33, 33 + 468, 33 + 468 + 21


def raw_from_pose(path: Path) -> np.ndarray:
    """One pose-format file -> (T, K, 3) in frame fractions, NaN where MediaPipe found nothing."""
    from pose_format import Pose

    pose = Pose.read(path.read_bytes())
    dims = pose.header.dimensions
    data = np.ma.filled(pose.body.data[:, 0].astype(np.float32), np.nan)  # (T, 543, 3)
    conf = pose.body.confidence[:, 0]
    data[conf <= 0] = np.nan
    data[..., 0] /= dims.width
    data[..., 1] /= dims.height
    data[..., 2] /= dims.width
    raw = np.full((len(data), K, 3), np.nan, np.float32)
    raw[:, : len(POSE_POINTS)] = data[:, list(POSE_POINTS)]
    raw[:, FACE_START:LEFT_HAND_START] = data[:, [HOLISTIC_FACE + i for i in FACE_POINTS]]
    raw[:, LEFT_HAND_START : LEFT_HAND_START + HAND_POINTS] = data[:, HOLISTIC_LEFT : HOLISTIC_LEFT + HAND_POINTS]
    raw[:, RIGHT_HAND_START : RIGHT_HAND_START + HAND_POINTS] = data[:, HOLISTIC_RIGHT : HOLISTIC_RIGHT + HAND_POINTS]
    return raw


def neck_ratio(clips: list[np.ndarray]) -> float:
    """Median vertical nose-to-shoulder-midpoint distance over shoulder width, across all frames."""
    frames = np.concatenate(clips)
    shoulders = frames[:, [POSE_LEFT_SHOULDER, POSE_RIGHT_SHOULDER]]
    width = np.abs(shoulders[:, 0, 0] - shoulders[:, 1, 0])
    neck = shoulders[:, :, 1].mean(1) - frames[:, POSE_NOSE, 1]
    ok = np.isfinite(width) & np.isfinite(neck) & (width > 0)
    return float(np.median(neck[ok] / width[ok]))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--poses", type=Path, required=True)
    a = ap.parse_args()
    files = sorted(p for p in a.poses.rglob("*.pose") if FILE.search(p.name))
    if not files:
        raise SystemExit(f"no sign_<id>_s<signer>_sess<n>_<rep>.pose files under {a.poses}")
    clips, metas = [], []
    for path in files:
        sign, signer, rep = FILE.search(path.name).groups()
        raw = raw_from_pose(path)
        if len(raw) >= MIN_CLIP_FRAMES:
            clips.append(raw)
            metas.append({"label": str(int(sign)), "signer_id": f"s{signer}", "rep": int(rep), "pose": path.name})
    scale = neck_ratio([c.raw for c in load_packed("msl")]) / neck_ratio(clips)
    for raw in clips:
        raw[..., 1] *= scale
    for m in metas:
        m["y_scale"] = round(scale, 4)
    save_packed(data_dir() / "packed", "karsl", clips, metas)
    signs = sorted({m["label"] for m in metas}, key=int)
    print(
        f"karsl: {len(clips)} clips, signs {signs}, signers {sorted({m['signer_id'] for m in metas})}, y x{scale:.3f}"
    )


if __name__ == "__main__":
    main()
