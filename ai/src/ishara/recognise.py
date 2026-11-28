"""Runtime recogniser for the worker: model artifacts in, contract recognition JSON out. No torch needed.

Artifacts (one directory per MODEL_VERSION): recogniser-<version>.onnx, vocab.json (API shape), manifest.json.
"""

import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from ishara.config import SCORE_TEMPERATURE, TOP_K_ALTERNATIVES
from ishara.features import FEATURE_DIM, __feature_version__, model_input
from ishara.segment import MessageEnded, Sign

FIRST_SIGN_INDEX = 2  # vocab.json: 0 = blank, 1 = false start, signs from 2 (shared with the API)
MAX_DURATION_S = 40.0  # contract bound on Recognition.duration_s
LANDMARKER_FILE = "holistic_landmarker.task"  # MediaPipe model shipped in the same directory


class ModelError(RuntimeError):
    """Artifacts are missing, inconsistent, or built for another feature version (worker: MODEL_LOAD_FAILED)."""


@dataclass(frozen=True)
class VocabSign:
    gloss_id: str
    gloss: str


def softmax(x: np.ndarray, temperature: float) -> np.ndarray:
    z = (x - x.max()) / temperature
    e = np.exp(z)
    return e / e.sum()


class Recogniser:
    def __init__(self, model_dir: str | Path, device: str = "cpu"):
        import onnxruntime as ort

        model_dir = Path(model_dir)
        try:
            manifest = json.loads((model_dir / "manifest.json").read_text(encoding="utf-8"))
            vocab = json.loads((model_dir / "vocab.json").read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise ModelError(f"cannot read model artifacts in {model_dir}") from exc
        if manifest.get("feature_version") != __feature_version__:
            raise ModelError(f"model feature version {manifest.get('feature_version')!r} != {__feature_version__!r}")
        if manifest.get("inputs", {}).get("features", [None, None, None])[2] != FEATURE_DIM:
            raise ModelError("model feature dimension does not match ishara.features.FEATURE_DIM")
        self.signs = self._parse_vocab(vocab)
        self.model_version: str = manifest["model_version"]
        self.threshold = float(manifest["confidence_threshold"])
        self.landmarker_path = model_dir / LANDMARKER_FILE
        if not self.landmarker_path.exists():
            raise ModelError(f"missing {LANDMARKER_FILE}")
        onnx_path = model_dir / f"recogniser-{self.model_version}.onnx"
        if not onnx_path.exists():
            raise ModelError(f"missing {onnx_path.name}")
        providers = ["CUDAExecutionProvider", "CPUExecutionProvider"] if device == "cuda" else ["CPUExecutionProvider"]
        self._session = ort.InferenceSession(str(onnx_path), providers=providers)
        n_out = self._session.get_outputs()[0].shape[-1]
        if n_out != len(self.signs):
            raise ModelError(f"model scores {n_out} glosses but vocab.json lists {len(self.signs)}")

    @staticmethod
    def _parse_vocab(vocab: list[dict]) -> list[VocabSign]:
        if not isinstance(vocab, list) or [v.get("index") for v in vocab] != list(range(len(vocab))):
            raise ModelError("vocab.json must be a list with indices 0..n-1 in order")
        signs = [VocabSign(v["gloss_id"], v["gloss"]) for v in vocab[FIRST_SIGN_INDEX:]]
        if not signs:
            raise ModelError("vocab.json has no signs")
        return signs

    def scores(self, raw: np.ndarray) -> np.ndarray:
        """Cosine score per vocabulary sign for one sign's raw landmarks (T, K, 3)."""
        x, mask = model_input(raw)
        out = self._session.run(["scores"], {"features": x[None], "mask": mask[None]})[0]
        return out[0]

    def recognise_sign(self, sign: Sign, index: int, message_start: float) -> dict:
        p = softmax(self.scores(sign.raw), SCORE_TEMPERATURE)
        order = np.argsort(p)[::-1]
        best = int(order[0])
        alternatives = [
            {"gloss": self.signs[k].gloss, "gloss_id": self.signs[k].gloss_id, "p": round(float(p[k]), 4)}
            for k in order[1 : 1 + TOP_K_ALTERNATIVES]
        ]
        confidence = float(p[best])
        return {
            "index": index,
            "gloss": self.signs[best].gloss,
            "gloss_id": self.signs[best].gloss_id,
            "start_s": round(max(0.0, sign.start_s - message_start), 3),
            "end_s": round(max(0.0, sign.end_s - message_start), 3),
            "confidence": round(confidence, 4),
            "uncertain": confidence < self.threshold,
            "alternatives": alternatives,
        }

    def build_recognition(self, segment_id: str, message: MessageEnded, signs: list[dict]) -> dict:
        """Assemble the contract Recognition object for one message."""

        def rel(span: tuple[float, float]) -> dict:
            return {
                "start_s": round(max(0.0, span[0] - message.start_s), 3),
                "end_s": round(max(0.0, span[1] - message.start_s), 3),
            }

        return {
            "segment_id": segment_id,
            "duration_s": round(min(MAX_DURATION_S, max(0.0, message.t - message.start_s)), 3),
            "model_version": self.model_version,
            "signs": signs,
            "removed": [rel(s) | {"reason": "no_sign"} for s in message.removed],
            "pauses": [rel(s) for s in message.pauses],
        }
