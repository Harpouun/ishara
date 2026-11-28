"""Pre-training landmarks from Hugging Face (danielelvs/<name>_mediapipe, MediaPipe Holistic, signer ids).

Reads only our columns from the parquet conversion with HTTP range requests (about 30% of each file).
python -m ishara.data.hf_landmarks ksl minds ufop include50
"""

import json
import sys
import urllib.request
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq

from ishara.data.packed import data_dir, save_packed
from ishara.features.layout import FACE_POINTS, POSE_POINTS

TREE = "https://huggingface.co/api/datasets/danielelvs/{n}_mediapipe/tree/refs%2Fconvert%2Fparquet/default/train"
FILE = "https://huggingface.co/datasets/danielelvs/{n}_mediapipe/resolve/refs%2Fconvert%2Fparquet/{p}"
CHUNK = 16 << 20
MERGE_GAP = 256 << 10
RETRIES = 5
TIMEOUT_S = 120
LANDMARK_PREFIXES = ("pose_", "face_", "hand_")
KEY_HINTS = ("video", "sample", "segment", "sequence")


def _get(url: str, start: int, end: int) -> bytes:
    req = urllib.request.Request(url, headers={"Range": f"bytes={start}-{end - 1}"})
    for attempt in range(RETRIES):
        try:
            with urllib.request.urlopen(req, timeout=TIMEOUT_S) as r:
                return r.read()
        except OSError:
            if attempt == RETRIES - 1:
                raise
    raise AssertionError("unreachable")


def _resolve(url: str) -> tuple[str, int]:
    with urllib.request.urlopen(urllib.request.Request(url, method="HEAD"), timeout=TIMEOUT_S) as r:
        return r.url, int(r.headers["Content-Length"])


def _sparse_parquet(url: str, size: int, wanted: set[str]) -> bytearray:
    """A file-sized buffer holding only the footer and the wanted column chunks."""
    flen = int.from_bytes(_get(url, size - 8, size)[:4], "little")
    buf = bytearray(size)
    buf[:4] = b"PAR1"
    buf[size - 8 - flen :] = _get(url, size - 8 - flen, size)
    md = pq.ParquetFile(pa.BufferReader(pa.py_buffer(buf))).metadata
    ranges = []
    for g in range(md.num_row_groups):
        rg = md.row_group(g)
        for c in range(rg.num_columns):
            col = rg.column(c)
            if col.path_in_schema in wanted:
                start = col.dictionary_page_offset or col.data_page_offset
                ranges.append((start, start + col.total_compressed_size))
    merged: list[list[int]] = []
    for s, e in sorted(ranges):
        if merged and s - merged[-1][1] < MERGE_GAP:
            merged[-1][1] = max(merged[-1][1], e)
        else:
            merged.append([s, e])
    chunks = [(a, min(a + CHUNK, e)) for s, e in merged for a in range(s, e, CHUNK)]
    with ThreadPoolExecutor(8) as ex:
        for (s, e), data in zip(chunks, ex.map(lambda r: _get(url, *r), chunks), strict=True):
            buf[s:e] = data
    return buf


def landmark_columns(schema: list[str]) -> list[str]:
    """Our landmarks as column names, for numbered (pose_11_x) and named (pose_left_shoulder_x) schemas alike,
    relying on columns following the MediaPipe landmark order."""

    def stems(prefix: str) -> list[str]:
        return [c[:-2] for c in schema if c.startswith(prefix) and c.endswith("_x")]

    pose, face, h0, h1 = stems("pose_"), stems("face_"), stems("hand_0_"), stems("hand_1_")
    if (len(pose), len(face), len(h0), len(h1)) != (33, 468, 21, 21):
        raise ValueError(f"unexpected landmark counts {len(pose)}, {len(face)}, {len(h0)}, {len(h1)}")
    picked = [pose[i] for i in POSE_POINTS] + [face[i] for i in FACE_POINTS] + h0 + h1
    return [f"{s}_{a}" for s in picked for a in "xyz"]


def fetch(name: str) -> None:
    files = json.load(urllib.request.urlopen(TREE.format(n=name), timeout=TIMEOUT_S))
    frames, order, meta = defaultdict(list), defaultdict(list), {}
    for f in sorted(files, key=lambda x: x["path"]):
        url, size = _resolve(FILE.format(n=name, p=f["path"]))
        schema = pq.ParquetFile(pa.BufferReader(pa.py_buffer(_sparse_parquet(url, size, set())))).schema_arrow.names
        meta_cols = [c for c in schema if not c.startswith(LANDMARK_PREFIXES)]
        lm = landmark_columns(schema)
        keys_cols = [c for c in meta_cols if any(k in c for k in KEY_HINTS)]
        table = pq.ParquetFile(pa.BufferReader(pa.py_buffer(_sparse_parquet(url, size, set(lm + meta_cols))))).read(
            columns=lm + meta_cols
        )
        arr = np.stack([table.column(c).to_numpy(zero_copy_only=False) for c in lm], 1).reshape(len(table), -1, 3)
        kv = [table.column(c).to_pylist() for c in keys_cols]
        keys = ["|".join(str(v[i]) for v in kv) for i in range(len(table))]
        fcol = next((c for c in ("frame_id", "frame") if c in meta_cols), None)
        fid = table.column(fcol).to_numpy(zero_copy_only=False) if fcol else np.arange(len(keys))
        other = {c: table.column(c).to_pylist() for c in meta_cols}
        for i, k in enumerate(keys):
            frames[k].append(arr[i].astype(np.float16))
            order[k].append(fid[i])
            if k not in meta:
                meta[k] = {c: "" if other[c][i] is None else str(other[c][i]) for c in meta_cols} | {"dataset": name}
        print(f"{name} {f['path']}: {len(meta)} clips so far", flush=True)
    clips = [np.stack(frames[k])[np.argsort(order[k], kind="stable")] for k in meta]
    save_packed(data_dir() / "packed", name, clips, list(meta.values()))
    print(f"{name}: {len(clips)} clips", flush=True)


if __name__ == "__main__":
    for dataset in sys.argv[1:]:
        fetch(dataset)
