"""The files that a creature is made of (requires blocking)."""

import hashlib
import os
from pathlib import Path

from kohakuterrarium.utils.file.atomic import read_all
from kohakuterrarium.utils.file.walk import ALWAYS_SKIP_NAMES

# What lies in the folder of a creature and is no part of it.
BESIDE = frozenset({".generations", "examples"})


def own_files(folder: Path) -> list[Path]:
    """The files a creature is made of, in a fixed order."""
    found: list[Path] = []
    for place, folders, names in os.walk(folder):
        top = Path(place) == Path(folder)
        folders[:] = sorted(
            one
            for one in folders
            if one not in ALWAYS_SKIP_NAMES and not (top and one in BESIDE)
        )
        found += [Path(place) / name for name in sorted(names)]
    return [one for one in found if one.suffix not in (".pyc", ".kt-tmp")]


def state_of_files(folder: Path) -> str:
    """A mark of what the files of a creature say; another one after every change."""
    told = hashlib.sha256()
    for path in own_files(folder):
        told.update(path.relative_to(folder).as_posix().encode())
        try:
            told.update(b"\0" + hashlib.sha256(read_all(path)).digest())
        except OSError:
            told.update(b"\0-")
    return told.hexdigest()[:16]


__all__ = ["own_files", "state_of_files"]
