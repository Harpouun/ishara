"""Artifact download and the start-up checks that make the worker refuse a model."""

from __future__ import annotations

import json
from pathlib import Path

import httpx
import pytest
from conftest import MODEL_VERSION, write_model_dir
from ishara.recognise import ModelError, Recogniser
from pydantic import ValidationError

from worker.config import Settings
from worker.models import fetch

BASE = "https://models.example.test/models"


def settings(**overrides) -> Settings:
    values = {
        "livekit_url": "wss://example.livekit.cloud",
        "livekit_api_key": "key",
        "livekit_api_secret": "secret",
        "livekit_agent_name": "ishara-worker",
        "model_base_url": BASE,
        "model_version": MODEL_VERSION,
    } | overrides
    return Settings(_env_file=None, **values)


class Blob:
    """Serves a model directory the way Blob storage lays it out, and records requests."""

    def __init__(self, source: Path) -> None:
        self.source = source
        self.requested: list[str] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requested.append(request.url.path)
        prefix = f"/models/{MODEL_VERSION}/"
        name = request.url.path.removeprefix(prefix)
        path = self.source / name
        if not request.url.path.startswith(prefix) or not path.is_file():
            return httpx.Response(404)
        return httpx.Response(200, content=path.read_bytes())


def test_fetch_downloads_a_loadable_model(model_dir, tmp_path):
    blob = Blob(model_dir)
    fetch(settings(), tmp_path, httpx.MockTransport(blob))
    assert sorted(p.name for p in tmp_path.iterdir()) == sorted(p.name for p in model_dir.iterdir())
    assert Recogniser(tmp_path).model_version == MODEL_VERSION


def test_feature_version_mismatch_is_refused_before_large_downloads(tmp_path):
    source = tmp_path / "src"
    source.mkdir()
    blob = Blob(write_model_dir(source, feature_version="0"))
    dest = tmp_path / "dest"
    dest.mkdir()
    with pytest.raises(ModelError, match="feature version"):
        fetch(settings(), dest, httpx.MockTransport(blob))
    assert blob.requested == [f"/models/{MODEL_VERSION}/manifest.json"]


def test_manifest_for_another_version_is_refused(model_dir, tmp_path):
    blob = Blob(model_dir)
    with pytest.raises(ModelError, match="manifest is for"):
        fetch(settings(model_version="other-0.1"), tmp_path, httpx.MockTransport(_alias(blob)))


def test_tampered_landmarker_is_refused(model_dir, tmp_path):
    source = tmp_path / "src"
    source.mkdir()
    for f in model_dir.iterdir():
        (source / f.name).write_bytes(f.read_bytes())
    (source / "holistic_landmarker.task").write_bytes(b"swapped")
    dest = tmp_path / "dest"
    dest.mkdir()
    with pytest.raises(ModelError, match="sha256"):
        fetch(settings(), dest, httpx.MockTransport(Blob(source)))


def test_missing_artifact_is_a_model_error(model_dir, tmp_path):
    source = tmp_path / "src"
    source.mkdir()
    for f in model_dir.iterdir():
        if f.suffix != ".onnx":
            (source / f.name).write_bytes(f.read_bytes())
    dest = tmp_path / "dest"
    dest.mkdir()
    with pytest.raises(ModelError, match="cannot download"):
        fetch(settings(), dest, httpx.MockTransport(Blob(source)))


def test_manifest_without_required_fields_is_refused(tmp_path):
    source = tmp_path / "src"
    source.mkdir()
    (source / "manifest.json").write_text(json.dumps({"model_version": MODEL_VERSION}))
    dest = tmp_path / "dest"
    dest.mkdir()
    with pytest.raises(ModelError, match="expected fields"):
        fetch(settings(), dest, httpx.MockTransport(Blob(source)))


@pytest.mark.parametrize(
    "overrides",
    [
        {"model_version": "../secrets"},
        {"model_version": "a..b"},
        {"model_version": "UPPER"},
        {"model_base_url": "http://models.example.test/models"},
        {"livekit_url": "ws://localhost:7880"},
        {"livekit_agent_name": ""},
        {"device": "tpu"},
        {"min_fps": 0},
    ],
)
def test_unsafe_settings_are_rejected(overrides):
    with pytest.raises(ValidationError):
        settings(**overrides)


def test_artifact_url_layout():
    assert settings().artifact_url("vocab.json") == f"{BASE}/{MODEL_VERSION}/vocab.json"


def _alias(blob: Blob):
    """Serves the test model under any version prefix, as a mislabelled upload would."""

    def handler(request: httpx.Request) -> httpx.Response:
        name = request.url.path.rsplit("/", 1)[-1]
        return httpx.Response(200, content=(blob.source / name).read_bytes())

    return handler
