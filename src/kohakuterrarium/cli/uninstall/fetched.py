"""What KT downloaded for itself outside of its installation: it can fetch it again."""

import asyncio
import os
import shutil
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from pathlib import Path

from kohakuterrarium.browser.program.here import PROGRAM
from kohakuterrarium.computer.desks import clear_place, kept_desks, used_places
from kohakuterrarium.computer.errors import ComputerError
from kohakuterrarium.computer.linux.docker.image import DesktopImage
from kohakuterrarium.computer.places.known import known_places
from kohakuterrarium.computer.places.protocol import Place
from kohakuterrarium.core.given.played.converter.here import CONVERTER
from kohakuterrarium.utils.config_dir import config_path

# The folder of each place below ``computer/`` in the config folder.
_FOLDERS = {
    "windows.background": "windows",
    "macos.background": "macos",
    "linux.wsl": "wsl",
    "linux.direct": "desks/hand",
    "android": "android",
    "windows.seat": "seat",
}
# What each is called in the list; keys of ``cli/words``.
_TITLES = {
    "windows.background": "what operates Windows programs",
    "macos.background": "what operates Mac programs",
    "linux.docker": "the image of the Linux desktop in Docker",
    "linux.wsl": "the Linux desktop in WSL",
    "linux.direct": "what operates virtual Linux screens",
    "android": "the virtual Android phone",
    "windows.seat": "the second Windows desktop",
}


@dataclass(frozen=True)
class Fetched:
    """One thing KT fetched; ``desks``: how many desktops of creatures live in it."""

    title: str
    remove: Callable[[], Awaitable[None]]
    folder: Path | None = None
    desks: int = 0


def size_of(path: Path) -> int:
    """The bytes of a file or of all files in a folder; blocks."""
    if not path.is_dir() or path.is_symlink():
        return path.lstat().st_size if os.path.lexists(path) else 0
    total = 0
    for root, _folders, files in os.walk(path):
        for name in files:
            try:
                total += os.lstat(os.path.join(root, name)).st_size
            except OSError:
                continue
    return total


def _folder(title: str, folder: Path) -> Fetched:
    async def remove() -> None:
        await asyncio.to_thread(shutil.rmtree, folder)

    return Fetched(title, remove, folder)


def _place(place: Place, folder: Path | None, desks: int) -> Fetched:
    async def remove() -> None:
        await clear_place(place)
        if folder is not None:
            await asyncio.to_thread(shutil.rmtree, folder, True)

    return Fetched(_TITLES[place.id], remove, folder, desks)


async def _has_image() -> bool:
    if shutil.which("docker") is None:
        return False
    try:
        return bool(await DesktopImage().usable())
    except ComputerError:
        return False


async def fetched() -> list[Fetched]:
    """All of it that is here."""
    home = config_path()
    parts = [
        _folder("the browser for creatures (Chromium)", PROGRAM.folder),
        _folder("what opens sounds and videos (PyAV)", CONVERTER.folder),
        _folder("cloudflared, for use from outside", home / "remote-access/programs"),
    ]
    found = [part for part in parts if part.folder.is_dir()]
    desks = [desk.place for desk in await kept_desks(used_places(), sizes=False)]
    for name, place in known_places().items():
        folder = home / "computer" / _FOLDERS[name] if name in _FOLDERS else None
        there = folder.is_dir() if folder else await _has_image()
        if there or name in desks:
            found.append(_place(place, folder, desks.count(name)))
    return found


__all__ = ["Fetched", "fetched", "size_of"]
