"""Get a file over HTTPS, check it, and unpack an archive."""

import asyncio
import hashlib
import os
import shutil
import stat
import zipfile
from collections.abc import Callable
from pathlib import Path

from kohakuterrarium.launcher.outside.told import way_of
from kohakuterrarium.utils.deferred import deferred_module
from kohakuterrarium.utils.fetching.errors import FetchError, UnreachableError
from kohakuterrarium.utils.file.atomic import replace_file
from kohakuterrarium.utils.outside.clients import async_client
from kohakuterrarium.utils.outside.refused import unreached

httpx = deferred_module("httpx")

WAIT_S = 60.0
# Seconds before each new try of a file that may be continued.
PAUSES = (1.0, 2.0, 5.0, 10.0, 20.0)
_LEADS_OUT = "the archive has a link that leads out: {}"
# The kind of a checksum by its length.
_DIGESTS = {40: "sha1", 64: "sha256", 128: "sha512"}
# Called with the bytes that are there.
Progress = Callable[[int], None]


async def fetch_text(url: str) -> str:
    try:
        async with _client() as client:
            answer = await client.get(url)
            answer.raise_for_status()
            return answer.text
    except httpx.HTTPError as exc:
        raise _failed(url, exc) from exc


async def fetch_file(
    url: str, target: Path, checksum: str, progress: Progress = lambda done: None
) -> None:
    """Put the file at ``url`` to ``target``. ``checksum`` is its SHA-1, SHA-256 or SHA-512.

    What cannot be had whole leaves nothing behind.
    """
    part = _part_of(target)
    try:
        part.unlink(missing_ok=True)
        await _receive(url, part, progress)
        await _finish(url, part, target, checksum)
    except httpx.HTTPError as exc:
        raise _failed(url, exc) from exc
    finally:
        part.unlink(missing_ok=True)


async def continue_file(
    url: str,
    target: Path,
    checksum: str = "",
    progress: Progress = lambda done: None,
    pauses: tuple[float, ...] = PAUSES,
) -> None:
    """As :func:`fetch_file`, for a large file whose content at ``url`` never changes.

    A break is tried again as long as something arrives between two breaks. What is
    there by then stays, and the next call goes on behind it. Nothing is tried again
    where nobody was reached. Without a ``checksum`` the length alone is checked.
    """
    part, waits = _part_of(target), iter(pauses)
    at_first = _size_of(part)
    while True:
        before = _size_of(part)
        try:
            await _receive(url, part, progress)
            break
        except httpx.HTTPStatusError as exc:
            raise _failed(url, exc) from exc
        except httpx.HTTPError as exc:
            if _size_of(part) > before:
                waits = iter(pauses)
            if way_of(exc) and _size_of(part) == at_first:
                raise _failed(url, exc) from exc
            pause = next(waits, None)
            if pause is None:
                raise _failed(url, exc) from exc
            await asyncio.sleep(pause)
    await _finish(url, part, target, checksum)


async def _receive(url: str, part: Path, progress: Progress) -> None:
    """Add to ``part`` what it lacks; the server decides whether it starts again."""
    part.parent.mkdir(parents=True, exist_ok=True)
    done = _size_of(part)
    headers = {"Accept-Encoding": "identity"}
    if done:
        headers["Range"] = f"bytes={done}-"
    async with (
        _client() as client,
        client.stream("GET", url, headers=headers) as answer,
    ):
        if answer.status_code == httpx.codes.REQUESTED_RANGE_NOT_SATISFIABLE:
            whole = answer.headers.get("Content-Range", "").rpartition("/")[2]
            if whole == str(done):
                return
            part.unlink()
            raise httpx.ReadError("the file is another one than before")
        answer.raise_for_status()
        goes_on = answer.status_code == httpx.codes.PARTIAL_CONTENT
        done = done if goes_on else 0
        with part.open("ab" if goes_on else "wb") as stream:
            async for chunk in answer.aiter_bytes():
                stream.write(chunk)
                done += len(chunk)
                progress(done)


async def _finish(url: str, part: Path, target: Path, checksum: str) -> None:
    if checksum and await asyncio.to_thread(_digest, part, checksum) != checksum:
        part.unlink()
        raise FetchError(f"{url} arrived damaged; try again")
    await asyncio.to_thread(replace_file, part, target)


def _digest(file: Path, like: str) -> str:
    digest = hashlib.new(_DIGESTS[len(like)])
    with file.open("rb") as stream:
        while block := stream.read(1 << 20):
            digest.update(block)
    return digest.hexdigest()


def _part_of(target: Path) -> Path:
    return target.with_name(f"{target.name}.part")


def _size_of(file: Path) -> int:
    return file.stat().st_size if file.is_file() else 0


def unpack(archive: Path, folder: Path) -> None:
    """Unpack ``archive`` into ``folder`` with the rights and links it holds (blocking).

    The links come last, so that nothing is written through them; none leads out.
    """
    folder.mkdir(parents=True, exist_ok=True)
    root = folder.resolve()
    links = {}
    with zipfile.ZipFile(archive) as packed:
        for entry in packed.infolist():
            mode = entry.external_attr >> 16
            if stat.S_ISLNK(mode):
                links[entry.filename] = packed.read(entry).decode("utf-8")
                continue
            written = Path(packed.extract(entry, folder))
            if mode and os.name != "nt" and written.is_file():
                written.chmod(mode & 0o777)
    for name, target in links.items():
        _link(root, name, target)
    # A link may lead out only by way of one that was made after it.
    for name in links:
        if not (root / name).resolve().is_relative_to(root):
            raise FetchError(_LEADS_OUT.format(name))


def _link(root: Path, name: str, target: str) -> None:
    place = root / name
    inside = place.parent.resolve().is_relative_to(root)
    if not inside or root not in (place.parent / target).resolve().parents:
        raise FetchError(_LEADS_OUT.format(name))
    place.parent.mkdir(parents=True, exist_ok=True)
    place.unlink(missing_ok=True)
    try:
        place.symlink_to(target)
    except OSError:
        shutil.copy(place.parent / target, place)


def _client() -> "httpx.AsyncClient":
    return async_client(timeout=WAIT_S, follow_redirects=True)


def _failed(url: str, exc: Exception) -> UnreachableError:
    if isinstance(exc, httpx.HTTPStatusError):
        return UnreachableError(f"could not get {url}: {exc}")
    return UnreachableError(f"{unreached(exc, url).plain()}\n{url}")
