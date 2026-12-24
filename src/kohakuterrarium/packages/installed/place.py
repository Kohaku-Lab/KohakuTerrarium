"""Putting a package into the packages folder as a whole, and taking it out.

What goes in or out lies beside it under a name of its own first. So a failure, or a file
that another program holds, leaves the installed package as it was.
"""

import time
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from kohakuterrarium.packages.fingerprint import file_digests
from kohakuterrarium.packages.installed.changes import (
    carry_over,
    changed_files,
    put_aside,
)
from kohakuterrarium.packages.installed.record import write_record
from kohakuterrarium.packages.installed.report import Report
from kohakuterrarium.packages.locations import packages_dir, remove_link
from kohakuterrarium.packages.manifest import _force_rmtree
from kohakuterrarium.utils.file.atomic import replace_file
from kohakuterrarium.utils.file.path import is_link
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# A virus scanner reads what was just written; Windows refuses to rename it so long.
_TRIES, _PAUSE_S = 5, 0.2


def _beside(name: str, what: str) -> Path:
    return packages_dir() / f"{name}.{what}-{uuid.uuid4().hex[:8]}"


@contextmanager
def staging(name: str) -> Iterator[Path]:
    """A place for the next version of package ``name``; nothing is left there."""
    _sweep()
    folder = _beside(name, "tmp")
    try:
        yield folder
    finally:
        _discard(folder)


def put(new: Path, name: str, report: Report, **record) -> Path:
    """Make the folder ``new`` the installed package ``name``, with its ``record``.

    Files the user changed in the one that is there are taken along.
    """
    target = packages_dir() / name
    write_record(new, **record)
    before: Path | None = None
    if is_link(target):
        target.unlink()
    elif target.exists():
        if _code(target) != _code(new):
            report.new_code.append(name)
        carry_over(name, target, new, changed_files(target), report)
        before = _beside(name, "bak")
        _move(target, before)
    try:
        _move(new, target)
    except OSError:
        if before is not None:
            _move(before, target)
        raise
    remove_link(name)
    if before is not None:
        _discard(before)
    return target


def take_out(name: str, report: Report) -> bool:
    """Remove a cloned or copied package; whether there was one.

    Files the user changed in it are put aside.
    """
    target = packages_dir() / name
    if is_link(target):
        target.unlink()
        return True
    if not target.exists():
        return False
    _sweep()
    changed = changed_files(target)
    gone = _beside(name, "gone")
    _move(target, gone)
    put_aside(name, gone, changed, report)
    _discard(gone)
    return True


def _code(root: Path) -> dict[str, str]:
    files = file_digests(root).items()
    return {name: content for name, content in files if name.endswith(".py")}


def _move(source: Path, target: Path) -> None:
    for _ in range(_TRIES):
        try:
            return replace_file(source, target)
        except PermissionError:
            time.sleep(_PAUSE_S)
    replace_file(source, target)


def _discard(folder: Path) -> None:
    """Delete ``folder`` if it is there; what cannot be deleted goes with the next one."""
    if not folder.exists():
        return
    try:
        _force_rmtree(folder)
    except OSError as error:
        logger.warning(
            "A folder is left over from a package", path=str(folder), error=str(error)
        )


def _sweep() -> None:
    """Delete what an earlier removal or update could not."""
    folder = packages_dir()
    for entry in folder.iterdir() if folder.is_dir() else ():
        name, _, what = entry.name.rpartition(".")
        replaced = what.startswith("bak-") and (folder / name).exists()
        if name and (what.startswith("gone-") or replaced):
            _discard(entry)


__all__ = ["put", "staging", "take_out"]
