"""Synthetic fixtures: keypoint frames and a tiny ONNX model in the export layout. No video."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np
import onnx
import pytest
from ishara import __feature_version__
from ishara.config import WINDOW_FRAMES
from ishara.features import FEATURE_DIM, K
from ishara.features.layout import (
    FACE_START,
    HAND_POINTS,
    LEFT_HAND_START,
    POSE_LEFT_SHOULDER,
    POSE_LEFT_WRIST,
    POSE_RIGHT_SHOULDER,
    POSE_RIGHT_WRIST,
    RIGHT_HAND_START,
)
from onnx import TensorProto, helper

REPO = Path(__file__).resolve().parents[2]
CONTRACT = REPO / "contracts" / "openapi.json"
EXAMPLES = REPO / "contracts" / "examples.json"
MODEL_VERSION = "test-0.0"
GLOSSES = [("head", "رأس"), ("water", "ماء"), ("doctor", "طبيب"), ("eat", "أكل")]
LANDMARKER_BYTES = b"not a real landmarker"


def keypoints(hands_up: bool, rng: np.random.Generator) -> np.ndarray:
    """One raw frame (K, 3): shoulders 0.2 apart at y=0.4, hands at chest height when up."""
    raw = np.full((K, 3), np.nan, np.float32)
    raw[:FACE_START] = rng.uniform(0.3, 0.7, (FACE_START, 3))
    raw[POSE_LEFT_SHOULDER] = (0.6, 0.4, 0.0)
    raw[POSE_RIGHT_SHOULDER] = (0.4, 0.4, 0.0)
    raw[FACE_START:LEFT_HAND_START] = rng.uniform(0.45, 0.55, (LEFT_HAND_START - FACE_START, 3))
    if hands_up:
        for start in (LEFT_HAND_START, RIGHT_HAND_START):
            raw[start : start + HAND_POINTS] = rng.uniform(0.4, 0.6, (HAND_POINTS, 3))
        raw[[POSE_LEFT_WRIST, POSE_RIGHT_WRIST], 1] = 0.5
    else:
        raw[[POSE_LEFT_WRIST, POSE_RIGHT_WRIST], 1] = 0.95
    return raw


def _tiny_model(n_signs: int) -> onnx.ModelProto:
    """scores = mean over time of the features @ W, with the mask consumed like the real model."""
    rng = np.random.default_rng(0)
    weight = rng.normal(size=(FEATURE_DIM, n_signs)).astype(np.float32)
    nodes = [
        helper.make_node("ReduceMean", ["features"], ["pooled"], axes=[1], keepdims=0),
        helper.make_node("MatMul", ["pooled", "W"], ["raw_scores"]),
        helper.make_node("Cast", ["mask"], ["mask_f"], to=TensorProto.FLOAT),
        helper.make_node("ReduceSum", ["mask_f", "axes"], ["count"], keepdims=1),
        helper.make_node("Mul", ["count", "zero"], ["no_op"]),
        helper.make_node("Add", ["raw_scores", "no_op"], ["scores"]),
    ]
    graph = helper.make_graph(
        nodes,
        "tiny",
        [
            helper.make_tensor_value_info(
                "features", TensorProto.FLOAT, [1, WINDOW_FRAMES, FEATURE_DIM]
            ),
            helper.make_tensor_value_info("mask", TensorProto.BOOL, [1, WINDOW_FRAMES]),
        ],
        [helper.make_tensor_value_info("scores", TensorProto.FLOAT, [1, n_signs])],
        initializer=[
            helper.make_tensor("W", TensorProto.FLOAT, weight.shape, weight.flatten()),
            helper.make_tensor("axes", TensorProto.INT64, [1], [1]),
            helper.make_tensor("zero", TensorProto.FLOAT, [], [0.0]),
        ],
    )
    return helper.make_model(graph, opset_imports=[helper.make_opsetid("", 17)], ir_version=8)


def write_model_dir(d: Path, feature_version: str = __feature_version__) -> Path:
    onnx.save(_tiny_model(len(GLOSSES)), d / f"recogniser-{MODEL_VERSION}.onnx")
    vocab = [
        {"index": 0, "gloss_id": "blank", "gloss": "<blank>"},
        {"index": 1, "gloss_id": "fs", "gloss": "<fs>"},
    ]
    vocab += [{"index": 2 + i, "gloss_id": g, "gloss": a} for i, (g, a) in enumerate(GLOSSES)]
    (d / "vocab.json").write_text(json.dumps(vocab, ensure_ascii=False), encoding="utf-8")
    (d / "holistic_landmarker.task").write_bytes(LANDMARKER_BYTES)
    manifest = {
        "model_version": MODEL_VERSION,
        "model_type": "embedding-prototype",
        "feature_version": feature_version,
        "confidence_threshold": 0.5,
        "score_floor": -1.0,
        "inputs": {"features": [1, WINDOW_FRAMES, FEATURE_DIM], "mask": [1, WINDOW_FRAMES]},
        "landmarker": {
            "file": "holistic_landmarker.task",
            "sha256": hashlib.sha256(LANDMARKER_BYTES).hexdigest(),
        },
    }
    (d / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    return d


@pytest.fixture(scope="session")
def model_dir(tmp_path_factory: pytest.TempPathFactory) -> Path:
    return write_model_dir(tmp_path_factory.mktemp("model"))


@pytest.fixture(scope="session")
def contract() -> dict:
    return json.loads(CONTRACT.read_text(encoding="utf-8"))


@pytest.fixture(scope="session")
def examples() -> dict:
    return json.loads(EXAMPLES.read_text(encoding="utf-8"))
