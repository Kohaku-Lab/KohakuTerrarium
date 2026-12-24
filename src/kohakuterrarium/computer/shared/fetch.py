"""Get a file over HTTPS, check it, and unpack an archive."""

import hashlib
import os
import shutil
import stat
import zipfile
from collections.abc import Callable
from pathlib import Path

import httpx

from kohakuterrarium.computer.errors import PlaceUnavailableError

TIMEOUT = httpx.Timeout(60.0, connect=20.0)
# Called with the bytes that are there.
Progress = Callable[[int], None]


async def fetch_text(url: str) -> str:
    try:
        async with httpx.AsyncClient(timeout=TIMEOUT, follow_redirects=True) as client:
            answer = await client.get(url)
            answer.raise_for_status()
            return answer.text
    except httpx.HTTPError as exc:
        raise _failed(url, exc) from exc


async def fetch_file(
    url: str, target: Path, checksum: str, progress: Progress = lambda done: None
) -> None:
    """Put the file at ``url`` to ``target``. ``checksum`` is its SHA-1 or SHA-256."""
    digest = hashlib.sha256() if len(checksum) == 64 else hashlib.sha1()
    part = target.with_name(f"{target.name}.part")
    part.parent.mkdir(parents=True, exist_ok=True)
    done = 0
    try:
        async with (
            httpx.AsyncClient(timeout=TIMEOUT, follow_redirects=True) as client,
            client.stream("GET", url) as answer,
        ):
            answer.raise_for_status()
            with part.open("wb") as stream:
                async for chunk in answer.aiter_bytes(1 << 20):
                    stream.write(chunk)
                    digest.update(chunk)
                    done += len(chunk)
                    progress(done)
        if digest.hexdigest() != checksum:
            raise PlaceUnavailableError(f"{url} arrived damaged; try again")
        os.replace(part, target)
    except httpx.HTTPError as exc:
        raise _failed(url, exc) from exc
    finally:
        part.unlink(missing_ok=True)


def unpack(archive: Path, folder: Path) -> None:
    """Unpack ``archive`` into ``folder`` with the rights and links it holds (blocking)."""
    folder.mkdir(parents=True, exist_ok=True)
    root = folder.resolve()
    with zipfile.ZipFile(archive) as packed:
        for entry in packed.infolist():
            mode = entry.external_attr >> 16
            if stat.S_ISLNK(mode):
                _link(root, entry.filename, packed.read(entry).decode("utf-8"))
                continue
            written = Path(packed.extract(entry, folder))
            if mode and os.name != "nt" and written.is_file():
                written.chmod(mode & 0o777)


def _link(root: Path, name: str, target: str) -> None:
    place = root / name
    if root not in (place.parent / target).resolve().parents:
        raise PlaceUnavailableError(f"the archive has a link that leads out: {name}")
    place.parent.mkdir(parents=True, exist_ok=True)
    place.unlink(missing_ok=True)
    try:
        place.symlink_to(target)
    except OSError:
        shutil.copy(place.parent / target, place)


def _failed(url: str, exc: httpx.HTTPError) -> PlaceUnavailableError:
    return PlaceUnavailableError(
        f"could not get {url}: {str(exc) or type(exc).__name__}"
    )
