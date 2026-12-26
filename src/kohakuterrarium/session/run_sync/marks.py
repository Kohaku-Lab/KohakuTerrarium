"""What both ends know a sub-agent run by without reading its conversation."""

import hashlib
import json
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from kohakuterrarium.session.json_safe import json_safe
from kohakuterrarium.session.state_sync.values import digest, to_text
from kohakuterrarium.session.store import SessionStore

# What a controller says of a run it was asked about.
HELD = "held"
MISSING = "missing"


def mark(meta: Mapping[str, Any]) -> list[Any]:
    """When a run was saved, and a fingerprint of its metadata."""
    told = json.dumps(json_safe(dict(meta)), sort_keys=True)
    return [meta.get("ts"), hashlib.sha256(told.encode()).hexdigest()]


def end_of(store: SessionStore, line: str) -> list[Any]:
    """How many rows the conversation ``line`` has in ``store``, and what the last says."""
    number = store.run_lines.last(line) if line else 0
    rows = store.run_lines.stored(line, number - 1) if number else []
    return [number, digest(to_text(rows[-1][1]))] if rows else [0, ""]


def fingerprint(path: Path) -> str:
    """The SHA-256 of a file, which is never whole in memory."""
    found = hashlib.sha256()
    with path.open("rb") as file:
        while piece := file.read(1 << 20):
            found.update(piece)
    return found.hexdigest()


__all__ = [
    "HELD",
    "MISSING",
    "end_of",
    "fingerprint",
    "mark",
]
