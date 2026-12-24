"""What a plugin learns about the creature it runs in."""

from dataclasses import dataclass
from pathlib import Path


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

    ``where`` is ``session``, ``team`` or ``kept``, ``changed`` the time of the last
    change. ``whole`` tells that the creature gets the full text at the start of a
    session and after a compaction, and not only the name or the beginning.
    """

    name: str
    text: str
    where: str
    changed: float
    whole: bool


__all__ = ["CreatureInfo", "MemoryNote"]
