"""A copy here of what KT reads of a project that lies at another place."""

import asyncio
import base64
import contextlib
import shutil
import time
from pathlib import Path, PurePosixPath
from typing import Any
from uuid import uuid4

from kohakuterrarium.hypha.there.project import skill_mark
from kohakuterrarium.utils.file.atomic import replace_file

# Of a skill that is brought there.
MOST_SKILL_BYTES = 32 * 1024 * 1024
# Copies of single files, for tools that run here, and how long an unused one stays.
BROUGHT = ".brought"
PART = ".part"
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
        found = await hands.ask(
            "kohakuterrarium.hypha.there.project:gather",
            folder=hands.place.folder,
            known=self._marks,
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
        for name, text in changed.items():
            if (path := self._inside(name)) is None:
                continue
            path.parent.mkdir(parents=True, exist_ok=True)
            put_whole(path, base64.b64decode(text))

    def _inside(self, name: str) -> Path | None:
        """The place of a file here; None for a name that leads out of the folder."""
        parts = PurePosixPath(name).parts
        if not parts or ".." in parts or any(c in name for c in ':\\*?"<>|\0'):
            return None
        path = (self.folder / name).resolve()
        return path if path.is_relative_to(self.folder.resolve()) else None

    def there(self, path: Path, folder: str) -> str:
        """What a path of the copy is there; empty for one that is not of the copy."""
        try:
            inside = path.resolve().relative_to(self.folder.resolve())
        except ValueError:
            return ""
        return f"{folder.rstrip('/')}/{inside.as_posix()}".rstrip("/.")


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
        if not path.is_file() or "__pycache__" in path.parts:
            continue
        data = path.read_bytes()
        room -= len(data)
        if room < 0:
            raise ValueError(f"The skill in {folder} is too large to bring there")
        files[path.relative_to(folder).as_posix()] = data
    return skill_mark(files), files


__all__ = ["BROUGHT", "ProjectCopy", "folder_files", "put_whole"]
