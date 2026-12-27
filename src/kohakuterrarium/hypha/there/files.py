"""Files of this place for KT, in pieces."""

import asyncio
import hashlib
import os
import shutil
from pathlib import Path
from typing import Any

from kohakuterrarium.hypha.there.state import alone, creature
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.file.atomic import replace_file

take_all_back = deferred("kohakuterrarium.utils.file.text.taking_back:take_all_back")

CACHE = Path("~/.cache/kohakuterrarium")
# Of a file that KT fetches whole.
MAX_FETCHED = 512 * 1024 * 1024


def facts(path: str) -> dict[str, Any]:
    """What a path is here."""
    found = Path(path)
    try:
        stat = found.stat()
    except OSError:
        return {"exists": False}
    return {
        "exists": True,
        "is_file": found.is_file(),
        "is_dir": found.is_dir(),
        "size": stat.st_size,
        "mtime_ns": stat.st_mtime_ns,
        "path": str(found.resolve()),
    }


def piece(path: str, at: int, size: int) -> bytes:
    """``size`` bytes of a file from ``at`` on; fewer at its end."""
    with open(path, "rb") as file:
        file.seek(at)
        return file.read(size)


def mark_read(who: str, path: str) -> list[list[Any]]:
    """Note that ``who`` has seen a file which KT opened for it."""
    stat = os.stat(path)
    state = creature(who)
    state.reads.record_read(path, stat.st_mtime_ns, False, stat.st_mtime)
    return state.news()


# Files that are on their way; what is not whole goes when KT is gone.
_PARTS: set[Path] = set()


def take_piece(target: Path, mark: str, at: int, last: bool, data: bytes) -> Path:
    """Write a piece of what will be ``target`` beside it; ``mark`` tells the senders of
    one file apart."""
    part = target.with_name(f".{target.name[:80]}.{mark[:32]}.kt-part")
    if at == 0:
        target.parent.mkdir(parents=True, exist_ok=True)
        _PARTS.add(part)
    with part.open("r+b" if at else "wb") as file:
        file.seek(at)
        file.write(data)
    if last:
        _PARTS.discard(part)
    return part


def drop_parts(mark: str = "") -> None:
    """Take away what did not arrive whole: of one sender, or of all."""
    for part in [one for one in _PARTS if not mark or f".{mark[:32]}." in one.name]:
        _PARTS.discard(part)
        part.unlink(missing_ok=True)


def put_piece(
    name: str, at: int, last: bool, digest: str, data: bytes, mark: str
) -> str:
    """Take in a file for KT's own folder here, and give its path once it is whole.

    ``name`` is a relative path of KT; a file that is there with it stays.
    """
    base = CACHE.expanduser().resolve()
    target = (base / name).resolve()
    if not target.is_relative_to(base):
        raise PermissionError(f"{name} is not in the folder of KT")
    if at == 0 and target.is_file() and _digest(target) == digest:
        return str(target)
    target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    part = take_piece(target, mark, at, last, data)
    if not last:
        return ""
    if _digest(part) != digest:
        part.unlink()
        raise OSError(f"{name} did not arrive whole")
    replace_file(part, target)
    return str(target)


async def write_piece(
    path: str, at: int, last: bool, data: bytes, mark: str
) -> dict[str, Any] | None:
    """Write a file of the user in pieces; what it is once it is whole."""
    target = Path(path)
    part = await asyncio.to_thread(take_piece, target, mark, at, last, data)
    if not last:
        return None
    async with alone([path]):
        await asyncio.to_thread(take_place, part, target)
    return facts(path)


def take_place(part: Path, target: Path) -> None:
    """Put a whole file in the place of the user's ``target``, with its rights."""
    if target.is_file():
        shutil.copymode(target, part)
    replace_file(part, target)


async def take_back(
    changes: list[dict[str, Any]], texts: dict[str, str], again: bool
) -> dict[str, Any]:
    """:func:`take_all_back` of files here."""
    async with alone(change["path"] for change in changes):
        return await asyncio.to_thread(take_all_back, changes, texts, again)


def allow(who: str, path: str) -> None:
    """Let ``who`` read a file that KT put here."""
    creature(who).allow(path)


def remove_kept() -> None:
    """Take away the one folder that KT has here."""
    shutil.rmtree(CACHE.expanduser(), ignore_errors=True)


def _digest(path: Path) -> str:
    found = hashlib.sha256()
    with path.open("rb") as file:
        while data := file.read(1024 * 1024):
            found.update(data)
    return found.hexdigest()


__all__ = [
    "allow",
    "drop_parts",
    "facts",
    "mark_read",
    "piece",
    "put_piece",
    "remove_kept",
    "take_back",
    "take_piece",
    "take_place",
    "write_piece",
]
