"""What a plugin learns about the creature it runs in."""

from dataclasses import dataclass
from pathlib import Path

# How a session stands that a plugin asks about.
SAVED = "saved"
DELETED = "deleted"
UNKNOWN = "unknown"
# Where a note is that is none of the creature's memory.
ELSEWHERE = "elsewhere"


@dataclass(frozen=True)
class CreatureInfo:
    """Who a creature is and where it works.

    ``name`` is the name it was created with, which no rename changes.
    ``config_ref`` is the reference it was built from, or the name of its config
    when it has none; a path is a whole one, and the same after its folder was
    moved. ``project_key`` is one per project, whatever subfolder or
    Git worktree of it the creature works in. ``called`` is the name it has now.
    """

    name: str
    config_ref: str
    project_key: str
    working_dir: Path
    called: str = ""


@dataclass(frozen=True)
class MemoryNote:
    """One note of a creature's memory.

    ``where`` is ``session``, ``team`` or ``kept``, or ``elsewhere`` for what whoever runs
    the creature keeps in front of it, such as a list, which ``name`` then says in words.
    ``changed`` is the time of the last change. ``whole`` tells that the creature gets the full text at the start of a
    session and after a compaction, and not only the name or the beginning.
    """

    name: str
    text: str
    where: str
    changed: float
    whole: bool


@dataclass(frozen=True)
class SessionInfo:
    """What became of a session that a plugin remembers.

    ``state`` is ``saved``, ``deleted`` when the user deleted it, or ``unknown`` when KT
    cannot say. ``hidden`` tells that the user has put it away in the list, ``given_by``
    is the name of the person who gave the user a copy, else empty.
    """

    session_id: str
    state: str = UNKNOWN
    hidden: bool = False
    given_by: str = ""


@dataclass(frozen=True)
class DriveInfo:
    """A Drive that a creature works on; a goal is one of the kind ``goal``.

    ``objective`` is what a goal asks for. ``status`` is ``active``, ``blocked``,
    ``paused``, ``completed``, ``cancelled`` or another one of ``DriveStatus``;
    ``stopped`` says why an active or a blocked one has no next turn. ``created`` and
    ``changed`` are times.
    """

    drive_id: str
    kind: str
    title: str
    status: str
    objective: str
    stopped: str
    created: float
    changed: float


__all__ = [
    "DELETED",
    "ELSEWHERE",
    "SAVED",
    "UNKNOWN",
    "CreatureInfo",
    "DriveInfo",
    "MemoryNote",
    "SessionInfo",
]
