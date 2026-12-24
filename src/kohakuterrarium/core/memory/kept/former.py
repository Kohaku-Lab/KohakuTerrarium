"""Kept notes of a project whose folder has another name or place by now."""

import os
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from kohakuterrarium.core.memory.kept.folder import ABOUT_NAME
from kohakuterrarium.core.memory.kept.form import SUFFIX
from kohakuterrarium.core.memory.kept.place import PROJECT, Place
from kohakuterrarium.utils.moved import pure_path, spelled, tell_moved, told
from kohakuterrarium.utils.project_key import key_of, project_root


@dataclass(frozen=True, slots=True)
class FormerProject:
    """A project folder that is gone, and how many kept notes it has."""

    name: str
    folder: str
    notes: int

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    def moved_to(self, working_dir: Path) -> None:
        """Remember that the project is the one around ``working_dir`` now (blocking)."""
        tell_moved(self.folder, str(project_root(working_dir)))


def former_projects(place: Place, working_dir: Path) -> list[FormerProject]:
    """Projects that lay beside the one of ``working_dir`` and are gone (blocking).

    A folder that was renamed leaves its notes under its former name. Those that
    another project goes on with already are left out.
    """
    if place.kind != PROJECT or not place.path.parent.is_dir():
        return []
    beside = project_root(working_dir).parent
    taken = {spelled(pure_path(old)) for old in told()}
    found = []
    for folder in place.path.parent.iterdir():
        root = _root_of(folder) if folder != place.path else None
        if root is None or root.parent != beside or os.path.exists(root):
            continue
        if spelled(root) in taken:
            continue
        if count := sum(1 for _ in folder.rglob(f"*{SUFFIX}")):
            found.append(FormerProject(root.name, str(root), count))
    return sorted(found, key=lambda one: one.notes, reverse=True)


def _root_of(folder: Path) -> Path | None:
    """The project folder whose notes lie in ``folder``."""
    try:
        about = Path((folder / ABOUT_NAME).read_text(encoding="utf-8").strip())
    except (OSError, ValueError):
        return None
    return next((p for p in (about, *about.parents) if key_of(p) == folder.name), None)
