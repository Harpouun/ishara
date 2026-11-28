"""Upload a model export and the sign clips to Azure Blob Storage, then check they are reachable anonymously.

Layout (what the API and worker env vars point to):
    models/<version>/recogniser-<version>.onnx, vocab.json, manifest.json, holistic_landmarker.task
    clips/<gloss_id>.mp4
python -m ishara.deploy --model-dir <export>/<version> --clips-dir <export>/clips
Credentials: AZURE_STORAGE_CONNECTION_STRING in the shell environment only (never in a file or in git).
"""

import argparse
import contextlib
import json
import os
import urllib.request
from pathlib import Path

MODELS_CONTAINER = "models"
CLIPS_CONTAINER = "clips"
CONTENT_TYPES = {
    ".onnx": "application/octet-stream",
    ".json": "application/json",
    ".task": "application/octet-stream",
    ".mp4": "video/mp4",
}
CACHE_CONTROL = "public, max-age=86400"  # versioned paths: a new model gets a new prefix, so caching is safe
CHECK_TIMEOUT_S = 30


def upload(service, container: str, name: str, path: Path) -> str:
    from azure.core.exceptions import ResourceExistsError
    from azure.storage.blob import ContentSettings

    client = service.get_container_client(container)
    with contextlib.suppress(ResourceExistsError):  # containers persist across deploys
        client.create_container(public_access="blob")
    settings = ContentSettings(
        content_type=CONTENT_TYPES.get(path.suffix, "application/octet-stream"), cache_control=CACHE_CONTROL
    )
    with open(path, "rb") as f:
        client.upload_blob(name, f, overwrite=True, content_settings=settings)
    return f"{client.url}/{name}"


def reachable(url: str) -> bool:
    try:
        with urllib.request.urlopen(urllib.request.Request(url, method="HEAD"), timeout=CHECK_TIMEOUT_S) as r:
            return r.status == 200
    except OSError:
        return False


def main() -> None:
    from azure.storage.blob import BlobServiceClient

    ap = argparse.ArgumentParser()
    ap.add_argument("--model-dir", type=Path, required=True)
    ap.add_argument("--clips-dir", type=Path, required=True)
    a = ap.parse_args()
    conn = os.environ.get("AZURE_STORAGE_CONNECTION_STRING")
    if not conn:
        raise SystemExit("set AZURE_STORAGE_CONNECTION_STRING in this shell first (see CLAUDE_DOCS/env-vars.md)")
    manifest = json.loads((a.model_dir / "manifest.json").read_text(encoding="utf-8"))
    version = manifest["model_version"]
    vocab = json.loads((a.model_dir / "vocab.json").read_text(encoding="utf-8"))
    clips = [a.clips_dir / f"{v['gloss_id']}.mp4" for v in vocab[2:]]
    missing = [p.name for p in clips if not p.exists()]
    if missing:
        raise SystemExit(f"clips missing for: {missing}")
    service = BlobServiceClient.from_connection_string(conn)
    urls = [upload(service, MODELS_CONTAINER, f"{version}/{p.name}", p) for p in sorted(a.model_dir.iterdir())]
    urls += [upload(service, CLIPS_CONTAINER, p.name, p) for p in clips]
    failed = [u for u in urls if not reachable(u)]
    base = service.url.rstrip("/")
    print(f"uploaded {len(urls)} files")
    print(f"MODEL_BASE_URL={base}/{MODELS_CONTAINER}\nMODEL_VERSION={version}")
    print(f"VOCAB_URL={base}/{MODELS_CONTAINER}/{version}/vocab.json\nCLIPS_BASE_URL={base}/{CLIPS_CONTAINER}")
    if failed:
        raise SystemExit(f"not reachable anonymously (enable blob public access on the account): {failed}")


if __name__ == "__main__":
    main()
