"""What a plugin learns about the creature it runs in."""

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class CreatureInfo:
    """Who a creature is and where it works.

    ``name`` is the name it was created with, which no rename changes.
    ``config_ref`` is the reference it was built from, or the name of its config
    when it has none. ``project_key`` is one per project, whatever subfolder or
    Git worktree of it the creature works in. ``called`` is the name it has now.
    """

    name: str
    config_ref: str
    project_key: str
    working_dir: Path
    called: str = ""


__all__ = ["CreatureInfo"]
