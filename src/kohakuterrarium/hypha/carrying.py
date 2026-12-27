"""Files that travel between this computer and the place a creature works at."""

import asyncio
import hashlib
import os
from pathlib import Path
from typing import Any
from uuid import uuid4

from kohakuterrarium.hypha.errors import OfThereError
from kohakuterrarium.hypha.lines.called import callers_of
from kohakuterrarium.hypha.place import CALLED, Place
from kohakuterrarium.hypha.project import (
    BROUGHT,
    ProjectCopy,
    folder_files,
    put_whole,
)
from kohakuterrarium.utils.config_dir import config_subdir

THERE_CALLS = "kohakuterrarium.hypha.there.calls"
THERE_FILES = "kohakuterrarium.hypha.there.files"
PIECE = 256 * 1024
# Pieces that are on the way together.
AT_ONCE = 8
MAX_FETCHED = 512 * 1024 * 1024
# Where a skill lies there that is a single file of here.
NO_FOLDER = "none, this skill is only this text"
# Names that Windows takes for a device, whatever their ending.
_DEVICES = frozenset(
    {"CON", "PRN", "AUX", "NUL"}
    | {f"{w}{n}" for w in ("COM", "LPT") for n in range(10)}
)


class CarriedFiles:
    """The part of :class:`Hands` that brings files here and puts files there."""

    place: Place
    who: str
    project: ProjectCopy
    folder: str
    _loop: asyncio.AbstractEventLoop
    link: Any
    ask: Any
    boxes: Any
    _reader: Any
    _took: Any

    def _init_files(self) -> None:
        # The full path there of each copy here.
        self._copies: dict[str, str] = {}

    def path_here(self, path: str, working_dir: Path) -> Path:
        """``path`` as one of this computer: a copy, or a file that a tool of here keeps
        in the ``working_dir`` it works in. Raises for a path of there (blocking)."""
        named = Path(os.path.normpath(working_dir / path))
        for own in (working_dir, self.project.folder):
            if named.is_relative_to(os.path.normpath(own)):
                found = named.resolve()
                if found.is_relative_to(own.resolve()):
                    return found
        raise OfThereError(
            f"{path} is a path of {self.place.label}, and this tool looks for files on "
            "the computer KT runs on"
        )

    async def resolved(self, path: str, context: Any = None) -> str:
        """What ``path`` of the creature is there; raises where it may not go."""
        reader = self._reader(getattr(context, "file_read_state", None))
        return await self.ask(
            f"{THERE_CALLS}:resolved",
            who=reader.who,
            folder=self.place.folder,
            path=path,
            sandbox=self.boxes(context),
        )

    async def facts(self, path: str) -> dict[str, Any]:
        """Whether a full path of there is a file or folder, its size and its time."""
        return await self.ask(f"{THERE_FILES}:facts", path=path)

    async def fetch(self, path: str, most: int = MAX_FETCHED) -> bytes:
        """The bytes of a file there, by its full path."""
        facts = await self.facts(path)
        if not facts["exists"]:
            raise FileNotFoundError(f"File not found: {path}")
        if not facts.get("is_file"):
            raise IsADirectoryError(f"Not a file: {path}")
        size = facts.get("size", 0)
        if size > most:
            raise ValueError(f"The file is too large to bring here: {size} bytes")
        link, room = await self.link(), asyncio.Semaphore(AT_ONCE)

        async def piece(at: int) -> bytes:
            async with room:
                data = await link.ask(
                    f"{THERE_FILES}:piece", path=path, at=at, size=PIECE
                )
                return data[:PIECE]

        return b"".join(await asyncio.gather(*map(piece, range(0, size, PIECE))))

    async def brought(self, path: str, context: Any = None) -> Path:
        """A copy here of a file that the creature named, for a tool that runs here."""
        there = await self.resolved(path, context)
        data = await self.fetch(there)
        return await asyncio.to_thread(self._copy, there, data)

    def _copy(self, there: str, data: bytes) -> Path:
        """Keep bytes of there under the last part of their name (blocking).

        A file has one place here, so that a changed one is known as the same.
        """
        digest = hashlib.sha256(f"{self.place.base}\0{there}".encode()).hexdigest()
        target = self._brought_folder(digest[:16]) / safe_name(there)
        self._copies[str(target)] = there
        if not target.is_file() or target.read_bytes() != data:
            put_whole(target, data)
        return target

    def brought_now(self, path: str, context: Any = None) -> Path:
        """:meth:`brought` for a thread, which waits; a copy that is here is given back."""
        if path in self._copies:
            return Path(path)
        bringing = self.brought(path, context)
        return asyncio.run_coroutine_threadsafe(bringing, self._loop).result()

    def beside_now(self, copy: Path, name: str, context: Any = None) -> Path:
        """The file ``name`` that a copied file names: beside it, or in the folder."""
        there = self._copies.get(str(copy), "")
        if there and not name.startswith("/"):
            try:
                beside = f"{there.rpartition('/')[0]}/{name}"
                return self.brought_now(beside, context)
            except (OSError, ValueError):
                pass
        return self.brought_now(name, context)

    def _scratch(self, there: str) -> Path:
        digest = hashlib.sha256(f"{self.who}\0{there}".encode()).hexdigest()[:16]
        target = self._brought_folder(digest) / safe_name(there)
        target.unlink(missing_ok=True)
        return target

    def _brought_folder(self, name: str) -> Path:
        """Below the folder that stands for the one there, where a tool of a package may
        look too."""
        folder = self.project.folder / BROUGHT / name
        folder.mkdir(parents=True, exist_ok=True)
        return folder

    async def put(self, source: Path | bytes, there: str) -> dict[str, Any]:
        """Write a file of here to a full path there."""
        data = source
        if isinstance(source, Path):
            data = await asyncio.to_thread(source.read_bytes)
        return await self._pieces(f"{THERE_FILES}:write_piece", data, path=there)

    async def put_kept(self, name: str, data: bytes, context: Any = None) -> str:
        """Put a file into KT's own folder there, for the creature to read; its path."""
        digest = hashlib.sha256(data).hexdigest()
        path = await self._pieces(
            f"{THERE_FILES}:put_piece", data, name=name, digest=digest
        )
        reader = self._reader(getattr(context, "file_read_state", None))
        await self.ask(f"{THERE_FILES}:allow", who=reader.who, path=path)
        return path

    async def put_given(self, path: Path) -> str:
        """Put a file that the user gave there, for the creature to open; its path."""
        data = await asyncio.to_thread(path.read_bytes)
        mark = hashlib.sha256(data).hexdigest()[:16]
        return await self.put_kept(f"given/{mark}/{safe_name(path.name)}", data)

    def given_now(self, path: Path) -> str:
        """:meth:`put_given` for a thread, which waits."""
        giving = self.put_given(path)
        return asyncio.run_coroutine_threadsafe(giving, self._loop).result()

    async def _pieces(self, do: str, data: bytes, **given: Any) -> Any:
        """Send ``data`` in pieces, one after the other; what the last one gives."""
        link, done, given["mark"] = await self.link(), None, uuid4().hex
        for at in range(0, max(len(data), 1), PIECE):
            last = at + PIECE >= len(data)
            done = await link.ask(
                do, data=data[at : at + PIECE], at=at, last=last, **given
            )
            if done:
                return done
        return done

    async def folder_there(self, folder: Path) -> str:
        """Where a skill of here lies there, brought first when it is not of there."""
        if there := self.project.there(folder, self.folder):
            return there
        if not await asyncio.to_thread((folder / "SKILL.md").is_file):
            # One file beside others that are none of its business.
            return NO_FOLDER
        name = f"skills/{safe_name(str(folder))}"
        mark, files = await asyncio.to_thread(folder_files, folder)
        home = ""
        for path, data in files.items():
            home = await self.put_kept(f"{name}-{mark}/{path}", data)
            home = home.removesuffix(f"/{path}")
        return home

    async def diff(self, against: str, of: str) -> tuple[str, bytes]:
        """The branch and the whole diff of the folder there, as ``git diff`` gives it."""
        found = await self.ask(
            "kohakuterrarium.hypha.there.git:diff",
            folder=self.place.folder,
            against=against,
            of=of,
        )
        return found["branch"], found["data"]

    async def saw(self, path: str, context: Any = None) -> None:
        """Note that the creature has seen a file which KT opened for it."""
        reader = self._reader(getattr(context, "file_read_state", None))
        rows = await self.ask(f"{THERE_FILES}:mark_read", who=reader.who, path=path)
        self._took(reader, rows)


def folder_for(place: Place, account: str = "") -> Path:
    """The folder of KT's own that stands here for ``place``, named as people call it.

    That of a machine that calls is of this machine, known by its mark, and of the
    ``account`` it called (blocking).
    """
    whose = ""
    if place.kind == CALLED:
        mark = callers_of(account).known.get(place.target, "")
        whose = f"{account}\0{mark}\0"
    digest = hashlib.sha256((whose + place.text).encode()).hexdigest()[:8]
    return config_subdir("hypha", "places", digest, safe_name(place.label))


def safe_name(path: str) -> str:
    """The last part of a path of there, as a name that every system takes."""
    last = path.replace("\\", "/").rstrip("/").rpartition("/")[2]
    kept = "".join(c if c.isalnum() or c in "._- " else "_" for c in last)
    kept = kept.strip(" .")[-60:].lstrip(" .")
    if kept.partition(".")[0].strip().upper() in _DEVICES:
        kept = f"_{kept}"
    return kept or "file"


__all__ = ["CarriedFiles", "MAX_FETCHED", "PIECE", "THERE_CALLS", "safe_name"]
