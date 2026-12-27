"""A release put together from the wheels it is made of, where its archive does not come.

The list of releases names every wheel with its checksum, so it does not matter which
mirror of the Python index one comes from. The tree is the one that
``scripts/build_release_tree.py`` packs, without the bytecode.
"""

import json
import shutil
import stat
import threading
import zipfile
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path, PurePosixPath
from typing import Any
from urllib.parse import unquote, urlsplit

from kohakuterrarium.launcher.downloader import DownloadError, download_to, sha256_of

_AT_ONCE = 4
# Where pip puts what a wheel holds apart from its modules, with ``--target``.
_PLACES = {"purelib": "", "platlib": "", "scripts": "bin", "data": ""}


def fetch_wheels(
    wheels: list[dict[str, Any]],
    folder: Path,
    progress: Callable[[int, int], None],
) -> list[Path]:
    """Bring every wheel into ``folder``; what is there from an earlier try stays.

    Raises :class:`DownloadError` when one does not come.
    """
    folder.mkdir(parents=True, exist_ok=True)
    whole = sum(int(wheel.get("size") or 0) for wheel in wheels)
    done: dict[str, int] = {}
    lock = threading.Lock()

    def bring(wheel: dict[str, Any]) -> Path:
        url, digest = wheel["url"], wheel["sha256"]
        file = folder / unquote(urlsplit(url).path.rpartition("/")[2])

        def told(count: int, _total: int) -> None:
            with lock:
                done[url] = count
                progress(sum(done.values()), whole)

        if file.is_file() and sha256_of(file) == digest:
            told(file.stat().st_size, 0)
        else:
            download_to(url, file, digest, progress=told)
        return file

    with ThreadPoolExecutor(_AT_ONCE, thread_name_prefix="kt-wheels") as pool:
        waiting = [pool.submit(bring, wheel) for wheel in wheels]
        try:
            return [one.result() for one in waiting]
        except BaseException:
            pool.shutdown(cancel_futures=True)
            raise


def put_together(
    files: list[Path],
    about: dict[str, Any],
    tree: Path,
    progress: Callable[[int, int], None],
) -> None:
    """Make the release ``tree`` of the wheels, with what it says ``about`` itself."""
    shutil.rmtree(tree, ignore_errors=True)
    site = tree / "site-packages"
    site.mkdir(parents=True)
    for number, file in enumerate(files):
        progress(number, len(files))
        try:
            _unpack(file, site)
        except (zipfile.BadZipFile, OSError) as error:
            raise DownloadError(f"cannot unpack {file.name}: {error}") from error
    text = json.dumps(about, indent=2, sort_keys=True)
    (tree / "manifest.json").write_text(f"{text}\n", encoding="utf-8")


def _unpack(file: Path, site: Path) -> None:
    with zipfile.ZipFile(file) as wheel:
        for entry in wheel.infolist():
            if entry.is_dir() or (place := _place_of(entry.filename)) is None:
                continue
            target = site / place
            target.parent.mkdir(parents=True, exist_ok=True)
            with wheel.open(entry) as source, target.open("wb") as out:
                shutil.copyfileobj(source, out, 1 << 20)
            if (entry.external_attr >> 16) & stat.S_IXUSR or place.parts[0] == "bin":
                target.chmod(0o755)


def _place_of(name: str) -> PurePosixPath | None:
    """Where ``name`` of a wheel goes; None for what a release does not need."""
    path = PurePosixPath(name)
    if path.is_absolute() or ".." in path.parts or "\\" in name or ":" in name:
        raise DownloadError(f"unsafe path in a wheel: {name!r}")
    first, *rest = path.parts
    if not first.endswith(".data") or len(rest) < 2:
        return path
    place = _PLACES.get(rest[0])
    return None if place is None else PurePosixPath(place, *rest[1:])


__all__ = ["fetch_wheels", "put_together"]
