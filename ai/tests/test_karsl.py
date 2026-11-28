import numpy as np

from helpers import frame
from ishara.data.karsl import POSE_NOSE, neck_ratio


def test_neck_ratio_tracks_vertical_stretch():
    rng = np.random.default_rng(0)
    clip = np.stack([frame(True, rng) for _ in range(10)])
    clip[:, POSE_NOSE, 1] = 0.25  # shoulders at y = 0.4, 0.2 apart: neck 0.15 = 0.75 shoulder widths
    stretched = clip.copy()
    stretched[..., 1] *= 2
    assert abs(neck_ratio([clip]) - 0.75) < 1e-6
    assert abs(neck_ratio([stretched]) / neck_ratio([clip]) - 2) < 1e-6
