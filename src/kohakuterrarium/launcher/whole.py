"""Whether the libraries of a release are all there, by the lists that came with them."""

import csv
import re
from pathlib import Path, PurePosixPath

from kohakuterrarium.launcher.paths import site_packages_dir

_LIBRARY = re.compile(r"\.(py|pyd|so|dll|dylib)$")
_TESTS = {"test", "tests"}
# Where pip puts what a wheel holds apart from its modules, with ``--target``.
_PLACES = {"purelib": "", "platlib": "", "scripts": "bin", "data": ""}


def place_of(path: PurePosixPath) -> PurePosixPath | None:
    """Where a file that a wheel calls ``path`` goes; None for what a release does not
    need."""
    first, *rest = path.parts
    if not first.endswith(".data") or len(rest) < 2:
        return path
    place = _PLACES.get(rest[0])
    return None if place is None else PurePosixPath(place, *rest[1:])


def has_all(record: str, site: Path) -> bool:
    """Whether the code that a package wrote down as its own in ``record`` is all in
    ``site``. The names may be those of the installer or those of the wheel."""
    for name, _, size in csv.reader(record.splitlines()):
        parts = PurePosixPath(name).parts
        # A script beside the libraries is no code of theirs, and KT's own tree has none.
        if not _LIBRARY.search(name) or ".." in parts or _TESTS.intersection(parts):
            continue
        if (place := place_of(PurePosixPath(name))) is None:
            continue
        try:
            found = (site / place).stat().st_size
        except OSError:
            return False
        # Signing or stripping a compiled library changes its size.
        if name.endswith(".py") and size and found != int(size):
            return False
    return True


def is_whole(version_root: Path) -> bool:
    """Whether every library of the release at ``version_root`` is there as it came."""
    site = site_packages_dir(version_root)
    records = list(site.glob("*.dist-info/RECORD"))
    try:
        return bool(records) and all(
            has_all(record.read_text(encoding="utf-8"), site) for record in records
        )
    except (OSError, ValueError):
        return False


__all__ = ["has_all", "is_whole", "place_of"]
