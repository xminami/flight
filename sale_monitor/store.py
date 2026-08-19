"""Persist last-seen hashes and feed entry IDs."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .util import ROOT


class StateStore:
    def __init__(self, path: Path | None = None) -> None:
        self.path = path or (ROOT / "state.json")
        self.data: dict[str, Any] = {"hashes": {}, "seen_ids": {}}
        self._load()

    def _load(self) -> None:
        if self.path.exists():
            try:
                self.data = json.loads(self.path.read_text(encoding="utf-8"))
            except (json.JSONDecodeError, OSError):
                self.data = {"hashes": {}, "seen_ids": {}}

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(
            json.dumps(self.data, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    def hash_changed(self, key: str, digest: str) -> bool:
        old = self.data.setdefault("hashes", {}).get(key)
        if old == digest:
            return False
        self.data["hashes"][key] = digest
        return True

    def set_hash(self, key: str, digest: str) -> None:
        self.data.setdefault("hashes", {})[key] = digest

    def mark_seen(self, feed: str, entry_id: str) -> bool:
        """Return True if this entry is new."""
        bucket = self.data.setdefault("seen_ids", {}).setdefault(feed, [])
        if entry_id in bucket:
            return False
        bucket.append(entry_id)
        # keep last 500 ids per feed
        if len(bucket) > 500:
            self.data["seen_ids"][feed] = bucket[-500:]
        return True
