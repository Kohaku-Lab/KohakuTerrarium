"""What KT itself reads of a project: its instructions, skills and sub-agents."""

import base64
import hashlib
from pathlib import Path
from typing import Any

from kohakuterrarium.hypha.there.calls import folder_here
from kohakuterrarium.utils.file.atomic import read_all

FILES = (
    "AGENTS.md",
    "AGENTS.override.md",
    "CLAUDE.md",
    "CLAUDE.local.md",
    ".claude/CLAUDE.md",
    ".kt/context.md",
    ".cursorrules",
    ".hermes.md",
)
FOLDERS = (
    ".claude/skills",
    ".claude/agents",
    ".claude/rules",
    ".agents/skills",
    ".kt/skills",
    ".kt/subagents",
)
MOST_FILES, MOST_BYTES, MOST_TOGETHER = 400, 256 * 1024, 4 * 1024 * 1024


def _named(base: Path) -> list[Path]:
    found = [path for name in FILES if (path := base / name).is_file()]
    for name in FOLDERS:
        if (base / name).is_dir():
            found += sorted(one for one in (base / name).rglob("*.md") if one.is_file())
    return found[:MOST_FILES]


def gather(folder: str, known: dict[str, str]) -> dict[str, Any]:
    """The files KT reads in ``folder``: all their marks, and those not ``known`` whole."""
    base, room = folder_here(folder), MOST_TOGETHER
    marks: dict[str, str] = {}
    changed: dict[str, str] = {}
    for path in _named(base):
        try:
            stat = path.stat()
            if stat.st_size > MOST_BYTES or stat.st_size > room:
                continue
            name = path.relative_to(base).as_posix()
            mark = f"{stat.st_mtime_ns}-{stat.st_size}"
            if known.get(name) != mark:
                data = read_all(path)
                changed[name] = base64.b64encode(data).decode("ascii")
        except OSError:
            continue
        room -= stat.st_size
        marks[name] = mark
    return {"folder": str(base), "marks": marks, "changed": changed}


def is_of_project(path: str) -> bool:
    """Whether a changed file may be one that :func:`gather` takes."""
    return path.endswith(FILES) or any(f"{name}/" in path for name in FOLDERS)


def skill_mark(files: dict[str, bytes]) -> str:
    """One name for the content of a folder."""
    found = hashlib.sha256()
    for name, data in sorted(files.items()):
        found.update(f"{name}\0{len(data)}\0".encode() + data)
    return found.hexdigest()[:16]


__all__ = ["FILES", "FOLDERS", "gather", "is_of_project", "skill_mark"]
