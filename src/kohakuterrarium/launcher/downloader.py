"""Download, verify, and safely extract launcher release archives.

Downloads require HTTPS and are atomically promoted only after SHA-256
verification. An archive is read once, from front to back, while several threads write
its files; path traversal and special entries are refused. Zstandard support remains
optional; gzip and uncompressed tar archives use the standard library.
"""

import hashlib
import os
import shutil
import stat
import tarfile
import urllib.request
import zlib
from collections import deque
from collections.abc import Iterator, Sequence
from concurrent.futures import Future, ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path
from typing import BinaryIO, Callable

from kohakuterrarium.launcher.feeds import USER_AGENT
from kohakuterrarium.launcher.log import get_logger
from kohakuterrarium.launcher.outside.fetch import NotReachedError, opened
from kohakuterrarium.launcher.outside.waiting import CONNECT_S
from kohakuterrarium.launcher.outside.ways import (
    came_from,
    elsewhere,
    goes_by,
    ways_to,
)
from kohakuterrarium.launcher.outside.ways.watch import ANSWER_S, Watch
from kohakuterrarium.launcher.urls import allowed_url, landed_url


class DownloadError(RuntimeError):
    """Report a download, integrity, or extraction failure to callers."""


# An antivirus looks at each file as it is closed: several wait for it at once.
WRITERS = 8
WAITING_FILES = 64

# A zero total indicates that the server omitted Content-Length.
ProgressCallback = Callable[[int, int], None]

# a damaged archive, or a disk that does not take what is in it
_UNPACK_ERRORS = (tarfile.TarError, OSError, EOFError, zlib.error)


def _noop_progress(done: int, total: int) -> None:
    return


def download_to(
    url: str,
    dest: Path,
    expected_sha256: str,
    *,
    progress: ProgressCallback | None = None,
    chunk_size: int = 65536,
    timeout: float = 30.0,
    instead: Sequence[str] = (),
) -> None:
    """Download an HTTPS resource and atomically verify it into ``dest``.

    Data is streamed into a temporary file, by another way that KT knows when the first
    one does not answer or crawls. Network, file, or checksum failures remove the
    temporary file and raise :class:`DownloadError`. ``instead`` are addresses of the
    same thing in another form: with them it is given up earlier, and as soon as it
    crawls and one of them is faster.
    """
    log = get_logger()
    if not allowed_url(url):
        raise DownloadError(f"refusing non-https URL {url!r}")
    progress = progress or _noop_progress
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".tmp")
    tmp.unlink(missing_ok=True)
    ways, first = ways_to(url, checked=True), None
    try:
        while ways:
            way, *ways = ways
            goes_by(url, way)
            whole = not tmp.exists()
            try:
                others = [*ways, *instead]
                if better := _receive(way, tmp, progress, chunk_size, timeout, others):
                    if better in instead:
                        raise DownloadError(f"{way} is slow, and {better} is not")
                    ways = [better, *(one for one in ways if one != better), way]
                    continue
                actual = sha256_of(tmp)
            except OSError as e:
                if isinstance(e, NotReachedError):
                    first = first or DownloadError(str(e))
                else:
                    first = first or DownloadError(f"download failed: {e}")
                continue
            except DownloadError as e:
                first = first or e
                continue
            if actual == expected_sha256.lower():
                came_from(url, way)
                tmp.replace(dest)
                source = f" from {elsewhere(url)}" if elsewhere(url) else ""
                size = dest.stat().st_size
                log.info(
                    "downloader: wrote %s%s (%d bytes, sha256 ok)", dest, source, size
                )
                return
            tmp.unlink()
            first = first or DownloadError(
                f"sha256 mismatch for {way}: expected {expected_sha256!r}, got {actual!r}"
            )
            # Pieces of several ways: this one is asked again for all of it.
            if not whole:
                ways = [way, *ways]
    finally:
        tmp.unlink(missing_ok=True)
    raise first


def _receive(
    url: str,
    tmp: Path,
    progress: ProgressCallback,
    chunk_size: int,
    timeout: float,
    others: list[str],
) -> str:
    """Add to ``tmp`` what it lacks; stops early with the better one of ``others``."""
    log, watch = get_logger(), Watch(others)
    done = tmp.stat().st_size if tmp.exists() else 0
    headers = {"User-Agent": USER_AGENT}
    if done:
        headers["Range"] = f"bytes={done}-"
    request = urllib.request.Request(url, headers=headers)
    connect = ANSWER_S if others else CONNECT_S
    with opened(request, timeout=timeout, connect=connect) as resp:
        landed = landed_url(resp, url)
        if not allowed_url(landed):
            raise DownloadError(f"refusing a redirect to {landed!r}")
        goes_on = bool(done) and resp.getcode() == 206
        done = done if goes_on else 0
        try:
            total = done + int(resp.headers.get("Content-Length") or 0)
        except ValueError:
            total = 0
        with tmp.open("ab" if goes_on else "wb") as out:
            watch.waits()
            while chunk := resp.read(chunk_size):
                better = watch.arrived(len(chunk))
                out.write(chunk)
                done += len(chunk)
                try:
                    progress(done, total)
                except Exception as e:  # pragma: no cover - callback isolation
                    log.debug("progress callback raised: %s", e)
                if better:
                    return better
                watch.waits()
    if total and done < total:
        raise OSError(f"{url} broke off after {done} of {total} bytes")
    return ""


def sha256_of(file: Path) -> str:
    seen = hashlib.sha256()
    with file.open("rb") as stream:
        while block := stream.read(1 << 20):
            seen.update(block)
    return seen.hexdigest()


@contextmanager
def _opened_archive(path: Path) -> Iterator[tuple[tarfile.TarFile, BinaryIO]]:
    """A supported archive to be read from front to back, and the file it lies in."""
    name = path.name.lower()
    if not name.endswith((".tar.zst", ".tzst", ".tar.gz", ".tgz", ".tar")):
        raise DownloadError(f"unrecognised tarball extension: {path.name}")
    with path.open("rb") as packed:
        if not name.endswith("zst"):
            mode = "r|" if name.endswith(".tar") else "r|gz"
            with tarfile.open(fileobj=packed, mode=mode) as tar:
                yield tar, packed
            return
        try:
            import zstandard  # noqa: PLC0415 - optional dep
        except ImportError as e:
            raise DownloadError(
                f"{path.name} requires the `zstandard` package "
                "(install it or use a .tar.gz mirror)"
            ) from e
        try:
            with (
                zstandard.ZstdDecompressor().stream_reader(packed) as plain,
                tarfile.open(fileobj=plain, mode="r|") as tar,
            ):
                yield tar, packed
        except zstandard.ZstdError as e:
            raise DownloadError(f"{path.name} is damaged: {e}") from e


def _place_of(member: tarfile.TarInfo, root: str) -> str:
    """Where ``member`` goes under ``root``; refuses what would leave it, and links."""
    if not (member.isreg() or member.isdir()):
        raise DownloadError(
            f"tarball contains a link or a device {member.name!r}; refusing"
        )
    place = os.path.normpath(os.path.join(root, member.name))
    if place != root and not place.startswith(root + os.sep):
        raise DownloadError(f"tarball member escapes root: {member.name!r}")
    return place


def _write(place: str, content: bytes, member: tarfile.TarInfo) -> None:
    """One file with its time, by which Python knows the bytecode that belongs to it."""
    with open(place, "wb") as out:
        out.write(content)
    if member.mode & stat.S_IXUSR:
        os.chmod(place, 0o755)
    os.utime(place, (member.mtime, member.mtime))


def extract_tarball(
    tarball: Path, dest_dir: Path, *, progress: ProgressCallback | None = None
) -> None:
    """Unpack a release archive into ``dest_dir``.

    ``progress`` gets how many bytes of the archive are read, and how many it has.

    Links, devices and members that would leave ``dest_dir`` are refused before they are
    written. Every failure is a :class:`DownloadError`; what was unpacked until then
    stays in ``dest_dir`` for the caller to remove.
    """
    try:
        dest_dir.mkdir(parents=True, exist_ok=True)
        root = str(dest_dir.resolve())
        size = tarball.stat().st_size
        folders = {root}
        writing: deque[Future] = deque()
        with (
            _opened_archive(tarball) as (tar, packed),
            ThreadPoolExecutor(WRITERS, thread_name_prefix="kt-unpack") as writers,
        ):
            for member in tar:
                place = _place_of(member, root)
                folder = place if member.isdir() else os.path.dirname(place)
                if folder not in folders:
                    os.makedirs(folder, exist_ok=True)
                    folders.add(folder)
                if member.isreg():
                    content = tar.extractfile(member).read()
                    writing.append(writers.submit(_write, place, content, member))
                if len(writing) > WAITING_FILES:
                    writing.popleft().result()
                if progress is not None:
                    progress(packed.tell(), size)
            for written in writing:
                written.result()
    except _UNPACK_ERRORS as e:
        raise DownloadError(f"tarball extract failed: {e}") from e


def fetch_and_extract(
    url: str,
    expected_sha256: str,
    tarball_cache: Path,
    extract_dir: Path,
    *,
    progress: ProgressCallback | None = None,
    unpacking: ProgressCallback | None = None,
    instead: Sequence[str] = (),
) -> None:
    """Download a verified archive and replace its extraction directory.

    ``progress`` tells of the download, ``unpacking`` of what follows it; ``instead`` as
    :func:`download_to` takes it.
    The verified archive remains in ``tarball_cache`` for caller-managed retry
    or cleanup. A failed extraction removes the partial destination.
    """
    download_to(url, tarball_cache, expected_sha256, progress=progress, instead=instead)
    if extract_dir.exists():
        shutil.rmtree(extract_dir, ignore_errors=True)
    try:
        extract_tarball(tarball_cache, extract_dir, progress=unpacking)
    except Exception:
        if extract_dir.exists():
            shutil.rmtree(extract_dir, ignore_errors=True)
        raise


__all__ = [
    "DownloadError",
    "ProgressCallback",
    "download_to",
    "extract_tarball",
    "fetch_and_extract",
    "sha256_of",
]
