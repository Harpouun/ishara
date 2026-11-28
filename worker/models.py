"""Model artifacts: download MODEL_VERSION from Blob, check it fits this ishara package, load it.

Artifacts land in a temporary directory that lives as long as the worker and is deleted on
exit. They are model weights, never conversation data.
"""

from __future__ import annotations

import hashlib
import logging
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import httpx
from ishara import __feature_version__
from ishara.recognise import LANDMARKER_FILE, ModelError, Recogniser
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from worker.config import (
    DOWNLOAD_CHUNK_BYTES,
    MAX_ARTIFACT_BYTES,
    MODEL_DOWNLOAD_TIMEOUT_S,
    Settings,
)

logger = logging.getLogger("ishara.worker")

MANIFEST_FILE = "manifest.json"
VOCAB_FILE = "vocab.json"


class _Landmarker(BaseModel):
    file: str
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")


class Manifest(BaseModel):
    """The fields of ishara.export's manifest.json the worker relies on; the rest is ignored."""

    model_config = ConfigDict(extra="ignore", protected_namespaces=())

    model_version: str
    feature_version: str
    landmarker: _Landmarker


def onnx_file(version: str) -> str:
    return f"recogniser-{version}.onnx"


def download(client: httpx.Client, url: str, dest: Path) -> bytes:
    """Stream one artifact to dest, refusing anything over MAX_ARTIFACT_BYTES."""
    digest = hashlib.sha256()
    size = 0
    try:
        with client.stream("GET", url) as response, dest.open("wb") as out:
            response.raise_for_status()
            for chunk in response.iter_bytes(DOWNLOAD_CHUNK_BYTES):
                size += len(chunk)
                if size > MAX_ARTIFACT_BYTES:
                    raise ModelError(f"{dest.name} is larger than {MAX_ARTIFACT_BYTES} bytes")
                digest.update(chunk)
                out.write(chunk)
    except httpx.HTTPError as exc:
        raise ModelError(f"cannot download {dest.name}: {type(exc).__name__}") from exc
    return digest.digest()


def check_manifest(manifest: Manifest, expected_version: str) -> None:
    if manifest.model_version != expected_version:
        raise ModelError(f"manifest is for {manifest.model_version!r}, not {expected_version!r}")
    if manifest.feature_version != __feature_version__:
        raise ModelError(
            f"model feature version {manifest.feature_version!r} does not match "
            f"ishara feature version {__feature_version__!r}"
        )
    if manifest.landmarker.file != LANDMARKER_FILE:
        raise ModelError(f"manifest names landmarker {manifest.landmarker.file!r}")


def fetch(settings: Settings, dest: Path, transport: httpx.BaseTransport | None = None) -> None:
    """Download and verify every artifact of settings.model_version into dest."""
    with httpx.Client(
        timeout=MODEL_DOWNLOAD_TIMEOUT_S, follow_redirects=False, transport=transport
    ) as client:
        download(client, settings.artifact_url(MANIFEST_FILE), dest / MANIFEST_FILE)
        try:
            manifest = Manifest.model_validate_json((dest / MANIFEST_FILE).read_bytes())
        except ValidationError as exc:
            raise ModelError("manifest.json does not have the expected fields") from exc
        # Checked before the large files are fetched, so a mismatch fails fast.
        check_manifest(manifest, settings.model_version)
        download(client, settings.artifact_url(VOCAB_FILE), dest / VOCAB_FILE)
        onnx = onnx_file(settings.model_version)
        download(client, settings.artifact_url(onnx), dest / onnx)
        landmarker = download(
            client, settings.artifact_url(LANDMARKER_FILE), dest / LANDMARKER_FILE
        )
    if landmarker.hex() != manifest.landmarker.sha256:
        raise ModelError(f"{LANDMARKER_FILE} does not match the sha256 in the manifest")


@contextmanager
def model_artifacts(settings: Settings) -> Iterator[Path]:
    """Yield a directory holding a verified model; it is deleted when the block ends.

    The recogniser is loaded once here so a broken model stops the worker before it
    registers with LiveKit, instead of failing in every room.
    """
    with tempfile.TemporaryDirectory(prefix="ishara-model-") as tmp:
        model_dir = Path(tmp)
        fetch(settings, model_dir)
        Recogniser(model_dir, settings.device)
        logger.info("model_ready", extra={"model_version": settings.model_version})
        yield model_dir
