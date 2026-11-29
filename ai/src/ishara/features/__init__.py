"""Keypoint features: the single definition shared by training and the worker.

Any change here bumps __feature_version__ and requires re-exporting the model; the worker refuses a model whose
manifest names another feature version.
"""

from ishara.features.layout import FACE_POINTS, HAND_POINTS, POSE_POINTS, K
from ishara.features.normalise import FEATURE_DIM, active_span, features, model_input, resample

__feature_version__ = "2"  # 2: y in REFERENCE_ASPECT frame units

__all__ = [
    "FACE_POINTS",
    "FEATURE_DIM",
    "HAND_POINTS",
    "K",
    "POSE_POINTS",
    "__feature_version__",
    "active_span",
    "features",
    "model_input",
    "resample",
]
