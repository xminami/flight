"""Shared helpers for sale monitor."""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)

ROOT = Path(__file__).resolve().parent


@dataclass
class Alert:
    source: str
    title: str
    message: str
    url: str
    snippets: list[str] = field(default_factory=list)


def sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8", errors="replace")).hexdigest()


def sale_fingerprint(text: str) -> str:
    """Stable hash input: keep sale-relevant lines, drop volatile markup."""
    lines: list[str] = []
    for raw in text.splitlines():
        line = normalize(raw)
        if not line:
            continue
        if re.search(
            r"(円|AUD|\$|搭乗|セール|sale|timesale|運賃|除外|対象|origin|destination|"
            r"SYD|MEL|PER|TYO|東京|悉尼|墨尔本|珀斯|oceani|オセアニア)",
            line,
            re.I,
        ):
            lines.append(line)
    if not lines:
        lines = [normalize(text)[:8000]]
    return "\n".join(sorted(set(lines)))


def normalize(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def find_snippets(
    text: str,
    keywords: Iterable[str],
    window: int = 120,
    limit: int = 8,
) -> list[str]:
    """Return text windows around keyword hits."""
    lower = text.lower()
    hits: list[str] = []
    seen: set[str] = set()
    for kw in keywords:
        if not kw:
            continue
        start = 0
        key = kw.lower()
        while True:
            idx = lower.find(key, start)
            if idx == -1:
                break
            chunk = normalize(text[max(0, idx - window) : idx + window])
            if chunk and chunk not in seen:
                seen.add(chunk)
                hits.append(chunk)
            start = idx + len(key)
            if len(hits) >= limit:
                return hits
    return hits


def relevant_snippets(text: str, config: dict) -> list[str]:
    trip = config.get("trip", {})
    keywords = list(trip.get("origin_names", [])) + list(
        trip.get("destination_names", [])
    )
    keywords += ["オセアニア", "oceani", "timesale", "hello blue", "セール", "sale"]
    snippets = find_snippets(text, keywords, window=140, limit=10)
    if not snippets:
        return []

    patterns = [re.compile(p, re.I) for p in config.get("price_patterns", [])]
    priced = [s for s in snippets if any(p.search(s) for p in patterns)]
    return priced or snippets[:5]
