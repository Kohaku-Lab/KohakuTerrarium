"""What a machine recorded of a session after another one went on with it.

The host keeps it in a file of its own, a part, below its copies of the sessions of
other machines and in no list, until it is a branch of the session.
"""

import hashlib
import json
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from kohakuterrarium.session.machines.holder import ends_left_by, workers_of
from kohakuterrarium.session.readonly.metadata import read_session_meta

PARTS_FOLDER = "parts"
_PREFIX = ".part-"
_RUNS = "-runs"
# In the metadata of a part: the session it belongs to, and the machine it is from.
PART_KEY = "part_of"
# In that: seconds that the clock of the machine was ahead of the one of the host.
AHEAD_KEY = "clock_ahead"
# Set once the machine has sent everything.
COMPLETE_KEY = "part_complete"


def is_part(session_id: str) -> bool:
    """Whether an id names a part and no session."""
    return session_id.startswith(_PREFIX)


def runs_part(part_id: str) -> str:
    """The part with the sub-agent runs that belong to ``part_id``, which comes later."""
    return f"{part_id}{_RUNS}"


def branch_of(part_id: str) -> str:
    """The part whose sub-agent runs are in the part ``part_id``."""
    return part_id.removesuffix(_RUNS)


def is_runs_part(session_id: str) -> bool:
    """Whether an id names a part that has only sub-agent runs."""
    return is_part(session_id) and session_id.endswith(_RUNS)


def kept_apart_as(part: Mapping[str, Any]) -> str:
    """The session that a part becomes when the one it belongs to is no more."""
    number = str(part["id"]).removeprefix(_PREFIX)[:8]
    return f"{part['session_id']}-fork-{number}"


def part_from(
    session_id: str, meta: Mapping[str, Any], machine: str
) -> dict[str, Any] | None:
    """What ``machine`` may send of a session that another one has now.

    None when it never had the session. The same parting always has the same id;
    ``known`` counts the events the session had when it was taken from the machine.
    """
    if machine not in workers_of(meta) or meta.get("on_node") == machine:
        return None
    known = ends_left_by(meta, machine)
    told = json.dumps([session_id, machine, known], sort_keys=True)
    number = hashlib.sha256(told.encode()).hexdigest()[:24]
    return {
        "id": f"{_PREFIX}{number}",
        "session_id": session_id,
        "machine": machine,
        "known": known,
    }


def complete_parts(folder: Path) -> list[str]:
    """The parts in ``folder`` that nobody has made a branch of yet. Reads the files."""
    found = [path for path in sorted(folder.glob(f"{_PREFIX}*.kohakutr"))]
    return [
        path.stem
        for path in found
        if read_session_meta(path, keys=(COMPLETE_KEY,)).get(COMPLETE_KEY)
    ]


__all__ = [
    "AHEAD_KEY",
    "COMPLETE_KEY",
    "PARTS_FOLDER",
    "PART_KEY",
    "branch_of",
    "complete_parts",
    "is_part",
    "is_runs_part",
    "kept_apart_as",
    "part_from",
    "runs_part",
]
