"""End to end on a tiny random model: export to ONNX, load as the worker does, check parity and the contract."""

import json
from pathlib import Path

import numpy as np
import pytest

torch = pytest.importorskip("torch")
pytest.importorskip("onnx")
jsonschema = pytest.importorskip("jsonschema")

from helpers import frame  # noqa: E402
from ishara.config import EMBEDDING_DIM, WINDOW_FRAMES  # noqa: E402
from ishara.features import FEATURE_DIM, __feature_version__, model_input  # noqa: E402
from ishara.models.encoder import Encoder, PrototypeRecogniser  # noqa: E402
from ishara.recognise import ModelError, Recogniser  # noqa: E402
from ishara.segment import MessageEnded, Sign  # noqa: E402

CONTRACT = Path(__file__).resolve().parents[2] / "contracts" / "openapi.json"
VERSION = "test-0.0"
GLOSSES = [("head", "رأس"), ("water", "ماء"), ("doctor", "طبيب"), ("eat", "أكل")]


@pytest.fixture(scope="module")
def model_dir(tmp_path_factory):
    torch.manual_seed(0)
    enc = Encoder(FEATURE_DIM).eval()
    refs = torch.nn.functional.normalize(torch.randn(6, EMBEDDING_DIM), dim=-1)
    model = PrototypeRecogniser(enc, refs, torch.tensor([0, 0, 1, 2, 3, 3]), len(GLOSSES)).eval()
    d = tmp_path_factory.mktemp("model")
    x, m = torch.zeros(1, WINDOW_FRAMES, FEATURE_DIM), torch.ones(1, WINDOW_FRAMES, dtype=torch.bool)
    torch.onnx.export(
        model,
        (x, m),
        d / f"recogniser-{VERSION}.onnx",
        input_names=["features", "mask"],
        output_names=["scores", "embedding"],
        opset_version=17,
        dynamo=False,
    )
    vocab = [{"index": 0, "gloss_id": "blank", "gloss": "<blank>"}, {"index": 1, "gloss_id": "fs", "gloss": "<fs>"}]
    vocab += [{"index": 2 + i, "gloss_id": g, "gloss": a} for i, (g, a) in enumerate(GLOSSES)]
    (d / "vocab.json").write_text(json.dumps(vocab, ensure_ascii=False), encoding="utf-8")
    manifest = {
        "model_version": VERSION,
        "feature_version": __feature_version__,
        "confidence_threshold": 0.5,
        "score_floor": -1.0,  # cosine never falls below it: rejection by score is tested on a copy
        "inputs": {"features": [1, WINDOW_FRAMES, FEATURE_DIM], "mask": [1, WINDOW_FRAMES]},
    }
    (d / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    (d / "holistic_landmarker.task").write_bytes(b"test")
    return d, model


def sign(rng, start=0.5, n=20):
    return Sign(np.stack([frame(True, rng) for _ in range(n)]), start, start + n / 30)


def test_onnx_matches_pytorch(model_dir):
    d, model = model_dir
    raw = sign(np.random.default_rng(0)).raw
    x, m = model_input(raw)
    with torch.no_grad():
        expected = model(torch.from_numpy(x[None]), torch.from_numpy(m[None]))[0].numpy()[0]
    assert np.abs(Recogniser(d).scores(raw) - expected).max() < 1e-4


def test_recognition_matches_contract(model_dir):
    d, _ = model_dir
    rec = Recogniser(d)
    rng = np.random.default_rng(1)
    signs = [rec.recognise_sign(sign(rng, 0.5), 0, 0.2), rec.recognise_sign(sign(rng, 1.6), 1, 0.2)]
    message = MessageEnded(t=3.4, start_s=0.2, pauses=[(1.2, 1.6)], removed=[(2.4, 2.5)])
    recognition = rec.build_recognition("seg_0001", message, signs)
    spec = json.loads(CONTRACT.read_text(encoding="utf-8"))
    schema = {"$ref": "#/components/schemas/Recognition", "components": spec["components"]}
    jsonschema.Draft202012Validator(schema).validate(recognition)
    first = recognition["signs"][0]
    assert first["gloss_id"] in dict(GLOSSES) and len(first["alternatives"]) == 3
    assert first["gloss_id"] not in {a["gloss_id"] for a in first["alternatives"]}
    assert first["uncertain"] == (first["confidence"] < 0.5)


def copy_with_manifest(model_dir, tmp_path, **changes) -> Path:
    d, _ = model_dir
    for f in d.iterdir():
        (tmp_path / f.name).write_bytes(f.read_bytes())
    manifest = json.loads((tmp_path / "manifest.json").read_text())
    for key, value in changes.items():
        if value is None:
            del manifest[key]
        else:
            manifest[key] = value
    (tmp_path / "manifest.json").write_text(json.dumps(manifest))
    return tmp_path


def validate(recognition: dict) -> None:
    spec = json.loads(CONTRACT.read_text(encoding="utf-8"))
    schema = {"$ref": "#/components/schemas/Recognition", "components": spec["components"]}
    jsonschema.Draft202012Validator(schema).validate(recognition)


def test_refuses_model_built_for_other_features(model_dir, tmp_path):
    with pytest.raises(ModelError):
        Recogniser(copy_with_manifest(model_dir, tmp_path, feature_version="0"))


def test_refuses_manifest_without_score_floor(model_dir, tmp_path):
    with pytest.raises(ModelError):
        Recogniser(copy_with_manifest(model_dir, tmp_path, score_floor=None))


def test_movement_without_hands_is_removed_not_guessed(model_dir):
    d, _ = model_dir
    rec = Recogniser(d)
    rng = np.random.default_rng(2)
    no_hands = Sign(np.stack([frame(False, rng) for _ in range(20)]), 1.0, 1.7)
    signs = [rec.recognise_sign(sign(rng, 0.3), 0, 0.2), rec.recognise_sign(no_hands, 1, 0.2)]
    signs.append(rec.recognise_sign(sign(rng, 2.0), 2, 0.2))
    recognition = rec.build_recognition("seg_0001", MessageEnded(t=3.4, start_s=0.2, removed=[(2.9, 3.0)]), signs)
    validate(recognition)
    assert [s["index"] for s in recognition["signs"]] == [0, 1]
    assert recognition["removed"] == [
        {"start_s": 0.8, "end_s": 1.5, "reason": "no_sign"},
        {"start_s": 2.7, "end_s": 2.8, "reason": "no_sign"},
    ]


def test_sign_below_score_floor_is_removed(model_dir, tmp_path):
    rec = Recogniser(copy_with_manifest(model_dir, tmp_path, score_floor=1.01))
    rng = np.random.default_rng(3)
    recognition = rec.build_recognition(
        "seg_0001", MessageEnded(t=2.0, start_s=0.2), [rec.recognise_sign(sign(rng, 0.5), 0, 0.2)]
    )
    validate(recognition)
    assert recognition["signs"] == []
    assert [r["reason"] for r in recognition["removed"]] == ["no_sign"]
