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
from collections.abc import Iterator
from concurrent.futures import Future, ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path
from typing import BinaryIO, Callable

from kohakuterrarium.launcher.feeds import USER_AGENT
from kohakuterrarium.launcher.log import get_logger
from kohakuterrarium.launcher.outside.fetch import NotReachedError, opened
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
) -> None:
    """Download an HTTPS resource and atomically verify it into ``dest``.

    Data is streamed through SHA-256 into a temporary file. Network, file, or
    checksum failures remove the temporary file and raise :class:`DownloadError`.
    """
    log = get_logger()
    if not allowed_url(url):
        raise DownloadError(f"refusing non-https URL {url!r}")
    progress = progress or _noop_progress
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".tmp")
    if tmp.exists():
        tmp.unlink()

    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    h = hashlib.sha256()
    done = 0
    total = 0
    try:
        with opened(req, timeout=timeout) as resp:
            landed = landed_url(resp, url)
            if not allowed_url(landed):
                raise DownloadError(f"refusing a redirect to {landed!r}")
            cl = resp.headers.get("Content-Length")
            if cl is not None:
                try:
                    total = int(cl)
                except ValueError:
                    total = 0
            with tmp.open("wb") as out:
                while True:
                    chunk = resp.read(chunk_size)
                    if not chunk:
                        break
                    out.write(chunk)
                    h.update(chunk)
                    done += len(chunk)
                    try:
                        progress(done, total)
                    except Exception as e:  # pragma: no cover - callback isolation
                        log.debug("progress callback raised: %s", e)
    except OSError as e:
        if tmp.exists():
            tmp.unlink()
        if isinstance(e, NotReachedError):
            raise DownloadError(str(e)) from e
        raise DownloadError(f"download failed: {e}") from e

    actual = h.hexdigest()
    if actual.lower() != expected_sha256.lower():
        tmp.unlink()
        raise DownloadError(
            f"sha256 mismatch for {url}: expected {expected_sha256!r}, got {actual!r}"
        )
    tmp.replace(dest)
    log.info("downloader: wrote %s (%d bytes, sha256 ok)", dest, done)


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
) -> None:
    """Download a verified archive and replace its extraction directory.

    ``progress`` tells of the download, ``unpacking`` of what follows it.
    The verified archive remains in ``tarball_cache`` for caller-managed retry
    or cleanup. A failed extraction removes the partial destination.
    """
    download_to(url, tarball_cache, expected_sha256, progress=progress)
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
]
