"""Snapshot cache: fetched API responses are stored as JSON under
data/snapshots/ so a backtest run is reproducible offline and does not
re-burn API quota. Snapshots contain market data only — never credentials.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

SNAPSHOT_DIR = Path(__file__).resolve().parents[3] / "data" / "snapshots"


def snapshot_path(name: str) -> Path:
    digest = hashlib.sha256(name.encode()).hexdigest()[:12]
    return SNAPSHOT_DIR / f"{name}-{digest}.json"


def save_snapshot(name: str, payload: dict) -> Path:
    SNAPSHOT_DIR.mkdir(parents=True, exist_ok=True)
    path = snapshot_path(name)
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path


def load_snapshot(name: str) -> dict | None:
    path = snapshot_path(name)
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))
