"""KT's own pack: 71 pictures, fetched when the user wants them."""

import asyncio
import os
import shutil
import tempfile
from pathlib import Path

from kohakuterrarium.stickers.pack import PACK_FILE, read_pack
from kohakuterrarium.stickers.shelf import home_folder, shelf
from kohakuterrarium.utils.fetching.errors import FetchError
from kohakuterrarium.utils.fetching.files import fetch_file, unpack
from kohakuterrarium.utils.fetching.once import SetUp
from kohakuterrarium.utils.file.atomic import move_to

OWN = "kohaku"
VERSION = 3
BYTES = 3080851
ADDRESS = (
    "https://github.com/Kohaku-Lab/KohakuTerrarium/releases/download/"
    "stickers-3/kohaku-stickers-3.zip"
)
SHA256 = "c2c650a3c907cb376d9e2233c5b889dab217b57b1621f1eafd8a34e54e7a11cc"
# Another place of the file; ``#sha256=...`` behind it names another content.
ELSEWHERE = "KT_STICKERS_URL"

_fetching = SetUp()


def offer() -> dict[str, int | bool]:
    """What there is to fetch, ``wanted`` while this KT does not have it (blocking)."""
    own = next((pack for pack in shelf().packs if pack.id == OWN), None)
    return {
        "bytes": BYTES,
        "wanted": own is None or own.version < VERSION,
        "running": _fetching.running,
    }


async def fetch() -> None:
    """Get the pack, or wait for the one who does."""
    await _fetching.run(_fetch, lambda stage: None)


async def _fetch(_report: object) -> None:
    address, _, checksum = os.environ.get(ELSEWHERE, "").partition("#sha256=")
    folder = await asyncio.to_thread(_room)
    try:
        packed = folder / "pack.zip"
        await fetch_file(address or ADDRESS, packed, checksum or SHA256)
        await asyncio.to_thread(_put, packed, folder)
    except OSError as exc:
        raise FetchError(f"the stickers could not be saved: {exc}") from exc
    finally:
        await asyncio.to_thread(shutil.rmtree, folder, ignore_errors=True)


def _room() -> Path:
    home = home_folder()
    home.mkdir(parents=True, exist_ok=True)
    return Path(tempfile.mkdtemp(prefix=".fetched-", dir=home))


def _put(packed: Path, folder: Path) -> None:
    """Put the pack in ``packed`` in the place of the one before."""
    new, place = folder / "new", home_folder() / OWN
    unpack(packed, new)
    if read_pack(new, OWN) is None:
        raise FetchError(f"the file has no {PACK_FILE} that can be read")
    if place.exists():
        move_to(place, folder / "old")
    move_to(new, place)


__all__ = ["fetch", "offer"]
