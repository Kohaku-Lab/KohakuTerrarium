"""Which folder holds the kept notes of a creature."""

import hashlib
import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from kohakuterrarium.core.shown_name import created_name
from kohakuterrarium.utils.config_dir import config_dir
from kohakuterrarium.utils.limits import limits_of
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.moved import first_at, found_at, spelled
from kohakuterrarium.utils.project_key import key_of, project_root

logger = get_logger(__name__)

PROJECT = "project"
CREATURE_FOLDER = "creature"
OTHER_FOLDER = "folder"

ROOT = "memory"
_UNSAFE_RE = re.compile(r"[^\w.-]+")
_KEY_HASH = re.compile(r"-[0-9a-f]{10}$")


@dataclass(frozen=True, slots=True)
class Place:
    """A folder of kept notes, and in ``name`` whom its notes are shared with."""

    path: Path
    kind: str
    name: str
    about: str = ""

    def to_dict(self) -> dict[str, str]:
        """The place as clients name it."""
        return {"kind": self.kind, "name": self.name, "path": str(self.path)}


def place_of(agent: Any, working_dir: Path) -> Place:
    """The folder the config of ``agent`` asks for (blocking).

    ``memory: {folder: project}`` shares the notes among all sessions in one
    project, ``creature`` among all sessions of one creature; anything else is
    the path of a folder, from the creature's config folder when relative.
    """
    config = agent.config
    root = Path(getattr(agent, "account_dir", None) or config_dir()) / ROOT
    wanted = str((config.memory or {}).get("folder") or PROJECT)
    base = getattr(config, "agent_path", None)
    if wanted == CREATURE_FOLDER:
        name = created_name(agent)
        key = _UNSAFE_RE.sub("-", name).strip("-.")[:40] or "creature"
        if base:
            where = spelled(first_at(os.path.realpath(base)))
            key += f"-{hashlib.sha256(where.encode()).hexdigest()[:10]}"
        about = f"{name} {base or ''}".strip()
        return Place(root / "creatures" / key, CREATURE_FOLDER, name, about)
    if wanted != PROJECT:
        path = found_at(Path(base or working_dir) / Path(wanted).expanduser())
        limits = limits_of(agent)
        refused = limits.refusal(path, "write") if limits is not None else None
        if not refused:
            return Place(path, OTHER_FOLDER, path.name)
        logger.warning(
            "Memory folder is closed to this account; the project's is used",
            path=str(path),
        )
    project = project_root(working_dir)
    key = key_of(project)
    name = project.name or _KEY_HASH.sub("", key)
    return Place(root / "projects" / key, PROJECT, name, str(working_dir))
