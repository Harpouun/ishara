"""RGB frames -> raw landmarks (K, 3) with MediaPipe Holistic. Frames are never stored."""

from pathlib import Path

import numpy as np

from ishara.features.layout import (
    FACE_POINTS,
    FACE_START,
    HAND_POINTS,
    LEFT_HAND_START,
    POSE_POINTS,
    RIGHT_HAND_START,
    K,
)


def raw_from_holistic(result) -> np.ndarray:
    """A HolisticLandmarker result -> (K, 3) float32, NaN where a part was not detected."""
    out = np.full((K, 3), np.nan, np.float32)

    def put(landmarks, keep, start: int) -> None:
        if landmarks:
            pts = np.array([[p.x, p.y, p.z] for p in landmarks], np.float32)
            out[start : start + len(keep)] = pts[list(keep)]

    put(result.pose_landmarks, POSE_POINTS, 0)
    put(result.face_landmarks, FACE_POINTS, FACE_START)
    put(result.left_hand_landmarks, range(HAND_POINTS), LEFT_HAND_START)
    put(result.right_hand_landmarks, range(HAND_POINTS), RIGHT_HAND_START)
    return out


RIGHT_ANGLES = {0: 0, 90: 1, 180: 2, 270: 3}


def upright(rgb: np.ndarray, rotation_deg: int) -> np.ndarray:
    """Turn the frame clockwise by rotation_deg (WebRTC/LiveKit: "rotate this much to display upright").
    Sideways frames drop recognition to chance (ai/reports, section 5) and MediaPipe expects people upright."""
    if rotation_deg not in RIGHT_ANGLES:
        raise ValueError(f"frame rotation must be 0, 90, 180 or 270 degrees, got {rotation_deg}")
    return np.ascontiguousarray(np.rot90(rgb, k=-RIGHT_ANGLES[rotation_deg]))


class HolisticExtractor:
    """Video-mode MediaPipe Holistic. One instance per stream; timestamps must increase."""

    def __init__(self, model_path: str | Path):
        import mediapipe as mp

        vision = mp.tasks.vision
        options = vision.HolisticLandmarkerOptions(
            base_options=mp.tasks.BaseOptions(model_asset_path=str(model_path)),
            running_mode=vision.RunningMode.VIDEO,
        )
        self._mp = mp
        self._landmarker = vision.HolisticLandmarker.create_from_options(options)

    def __call__(self, rgb: np.ndarray, timestamp_ms: int, rotation_deg: int = 0) -> np.ndarray:
        """rotation_deg: the frame's rotation metadata (LiveKit VideoFrame.rotation), applied before detection."""
        image = self._mp.Image(image_format=self._mp.ImageFormat.SRGB, data=upright(rgb, rotation_deg))
        return raw_from_holistic(self._landmarker.detect_for_video(image, timestamp_ms))

    def close(self) -> None:
        self._landmarker.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc) -> None:
        self.close()
