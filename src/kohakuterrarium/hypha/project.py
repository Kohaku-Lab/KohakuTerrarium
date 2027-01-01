"""A copy here of what KT reads of a project that lies at another place."""

import asyncio
import base64
import contextlib
import re
import shutil
import time
from pathlib import Path
from typing import Any
from uuid import uuid4

from kohakuterrarium.hypha.there.project import (
    FILES,
    FOLDERS,
    MOST_BYTES,
    MOST_FILES,
    MOST_TOGETHER,
    skill_mark,
)
from kohakuterrarium.utils.file.atomic import read_all, replace_file
from kohakuterrarium.utils.file.path import real_path

# Of a skill that is brought there.
MOST_SKILL_BYTES = 32 * 1024 * 1024
# Copies of single files, for tools that run here, and how long an unused one stays.
BROUGHT = ".brought"
PART = ".part"
# A part of a path that every system takes and that leads nowhere else.
_PLAIN_NAME = re.compile(
    r"(?!(?i:con|prn|aux|nul|com\d|lpt\d)(?:\.|$))\w[\w .+-]*(?<![ .])"
)
OLD_S = 7 * 24 * 3600


class ProjectCopy:
    """The folder that stands here for the one there.

    It holds the instructions, skills and sub-agents of the project and nothing else, so
    a part of KT that looks for any other file of it finds none. All creatures that work
    there share it, also those of another KT on this computer.
    """

    def __init__(self, folder: Path) -> None:
        self.folder = folder
        self._marks: dict[str, str] = {}

    async def follow(self, hands: Any) -> bool:
        """Take in what has changed there; whether anything has."""
        found = _readable(
            await hands.ask(
                "kohakuterrarium.hypha.there.project:gather",
                folder=hands.place.folder,
                known=self._marks,
            )
        )
        former = self._marks or await asyncio.to_thread(self._held)
        gone = former.keys() - found["marks"].keys()
        if not gone and not found["changed"]:
            return False
        await asyncio.to_thread(self._take, found["changed"], gone)
        self._marks = found["marks"]
        return True

    def begin(self) -> None:
        """Have the folder, without copies that nobody has used for long (blocking)."""
        copies = self.folder / BROUGHT
        copies.mkdir(parents=True, exist_ok=True)
        oldest = time.time() - OLD_S
        for one in copies.iterdir():
            with contextlib.suppress(OSError):
                newest = max([one.stat().st_mtime, *map(_time_of, one.iterdir())])
                if newest < oldest:
                    shutil.rmtree(one, ignore_errors=True)

    def _held(self) -> dict[str, str]:
        """The files that an earlier visit left here, by name (blocking)."""
        files = (path for path in self.folder.rglob("*") if path.is_file())
        whole = (path for path in files if path.suffix != PART)
        names = (path.relative_to(self.folder).as_posix() for path in whole)
        return {name: "" for name in names if not name.startswith(f"{BROUGHT}/")}

    def _take(self, changed: dict[str, str], gone: set[str]) -> None:
        for name in gone:
            if (path := self._inside(name)) is not None:
                path.unlink(missing_ok=True)
        room = MOST_TOGETHER
        for name, text in changed.items():
            data = base64.b64decode(text)
            room -= len(data)
            if len(data) > MOST_BYTES or room < 0:
                continue
            if (path := self._inside(name)) is None:
                continue
            path.parent.mkdir(parents=True, exist_ok=True)
            put_whole(path, data)

    def _inside(self, name: str) -> Path | None:
        """The place of a file here; None for a name that leads out of the folder."""
        if not is_readable(name):
            return None
        path = real_path(self.folder / name)
        return path if path.is_relative_to(real_path(self.folder)) else None

    def there(self, path: Path, folder: str) -> str:
        """What a path of the copy is there; empty for one that is not of the copy."""
        try:
            inside = real_path(path).relative_to(real_path(self.folder))
        except ValueError:
            return ""
        return f"{folder.rstrip('/')}/{inside.as_posix()}".rstrip("/.")


def _readable(found: dict[str, Any]) -> dict[str, dict[str, str]]:
    """The texts among what the other computer calls files of the project."""
    marks = [name for name in found["marks"] if is_readable(name)][:MOST_FILES]
    return {
        part: {name: found[part][name] for name in marks if name in found[part]}
        for part in ("marks", "changed")
    }


def is_readable(name: str) -> bool:
    """Whether ``name`` is a text of a project that the model reads: its instructions, a
    skill or a sub-agent. No name of a file that KT would run or import is."""
    if name in FILES:
        return True
    folder = next((one for one in FOLDERS if name.startswith(f"{one}/")), None)
    if folder is None or not name.endswith(".md") or len(name) > 240:
        return False
    parts = name[len(folder) + 1 :].split("/")
    return len(parts) <= 6 and all(map(_PLAIN_NAME.fullmatch, parts))


def _time_of(path: Path) -> float:
    return path.stat().st_mtime


def put_whole(target: Path, data: bytes) -> None:
    """Write a file that others may read or write at the same time (blocking)."""
    part = target.with_name(f".{uuid4().hex}{PART}")
    part.write_bytes(data)
    replace_file(part, target)


def folder_files(folder: Path) -> tuple[str, dict[str, bytes]]:
    """The files of a skill that lies here, and a name for all of them (blocking)."""
    files, room = {}, MOST_SKILL_BYTES
    for path in sorted(folder.rglob("*")):
        inside = path.relative_to(folder)
        # Hidden files, such as ``.env``, are none of a skill.
        if any(part.startswith((".", "__pycache__")) for part in inside.parts):
            continue
        if not path.is_file():
            continue
        data = read_all(path)
        room -= len(data)
        if room < 0:
            raise ValueError(f"The skill in {folder} is too large to bring there")
        files[path.relative_to(folder).as_posix()] = data
    return skill_mark(files), files


__all__ = ["BROUGHT", "ProjectCopy", "folder_files", "is_readable", "put_whole"]
