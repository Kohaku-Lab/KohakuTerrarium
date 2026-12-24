"""What both ends know a sub-agent run by without reading its conversation."""

import hashlib
import json
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from kohakuterrarium.session.json_safe import json_safe

# In the artifact folder: the conversations on their way in.
INCOMING_RUNS = ".incoming-runs"

# What a controller says of a run it was asked about.
HELD = "held"
OTHER_META = "other_meta"
MISSING = "missing"


def mark(meta: Mapping[str, Any]) -> list[Any]:
    """When the conversation of a run was saved, and a fingerprint of its metadata."""
    told = json.dumps(json_safe(dict(meta)), sort_keys=True)
    return [meta.get("ts"), hashlib.sha256(told.encode()).hexdigest()]


def standing(held: Mapping[str, Any] | None, sent: list[Any]) -> str:
    """How the run with the metadata ``held`` compares with one marked ``sent``."""
    if held is None:
        return MISSING
    own = mark(held)
    if own == sent:
        return HELD
    return OTHER_META if own[0] == sent[0] else MISSING


def fingerprint(path: Path) -> str:
    """The SHA-256 of a file, which is never whole in memory."""
    found = hashlib.sha256()
    with path.open("rb") as file:
        while piece := file.read(1 << 20):
            found.update(piece)
    return found.hexdigest()


__all__ = [
    "HELD",
    "INCOMING_RUNS",
    "MISSING",
    "OTHER_META",
    "fingerprint",
    "mark",
    "standing",
]
