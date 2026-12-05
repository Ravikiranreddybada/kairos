"""Pinned training data: content-addressed Parquet files beside the model runs.

DVC or lakeFS would plug in behind ``save``/``load``; both only need the key and hash
the manifest records.
"""

from __future__ import annotations

import hashlib
import io
from typing import Any

import pandas as pd

from kairos.forecasting.registry import ArtifactStore


def save(store: ArtifactStore, frames: dict[str, pd.DataFrame]) -> dict[str, Any]:
    recorded = {}
    for name, frame in frames.items():
        buffer = io.BytesIO()
        frame.to_parquet(buffer, index=False)
        content = buffer.getvalue()
        digest = hashlib.sha256(content).hexdigest()
        key = f"snapshots/{digest}.parquet"
        if not store.exists(key):  # same bytes, same key: unchanged data is stored once
            store.put(key, content, immutable=True)
        recorded[name] = {"key": key, "sha256": digest, "rows": len(frame)}
    return recorded


def load(store: ArtifactStore, recorded: dict[str, Any]) -> dict[str, pd.DataFrame]:
    frames = {}
    for name, entry in recorded.items():
        content = store.get(entry["key"])
        if hashlib.sha256(content).hexdigest() != entry["sha256"]:
            raise ValueError(f"snapshot {name} does not match its recorded hash")
        frames[name] = pd.read_parquet(io.BytesIO(content))
    return frames
