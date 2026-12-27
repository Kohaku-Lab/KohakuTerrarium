"""What the user changed in an installed package, taken along into its next version."""

import shutil
import time
from collections.abc import Iterable
from pathlib import Path

from kohakuterrarium.packages import git_backend
from kohakuterrarium.packages.fingerprint import (
    INFO_NAME,
    digest,
    file_digests,
    is_same_text,
)
from kohakuterrarium.packages.installed.record import read_record
from kohakuterrarium.packages.installed.report import Report
from kohakuterrarium.packages.locations import packages_dir
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# In place of a digest: the file did not come with the package.
ADDED = ""
_NAMED_FILES = 5


def changed_files(root: Path) -> dict[str, str | None]:
    """The files that differ from those the package came with, and the digest they had.

    None stands for one that is not known: an older KT kept no digests, and git alone
    tells which files changed.
    """
    came = (read_record(root) or {}).get("files")
    if isinstance(came, dict):
        return {
            name: came.get(name, ADDED)
            for name, content in file_digests(root).items()
            if content != came.get(name)
        }
    if not (root / ".git").exists():
        return {}
    return {
        name: None if known else ADDED
        for name, known in git_backend.changed_files(root).items()
        if (root / name).is_file()
        and Path(name).name != INFO_NAME
        and "__pycache__" not in Path(name).parts
    }


def kept_folder(name: str) -> Path:
    """Where files of the user are put that the new version of ``name`` has too."""
    at = time.strftime("%Y%m%d-%H%M%S")
    return packages_dir().parent / "package-changes" / name / at


def carry_over(
    name: str, old: Path, new: Path, changed: dict[str, str | None], report: Report
) -> None:
    """Bring the ``changed`` files of ``old`` into the new version in ``new``.

    A file that the new version did not change stays as the user left it. Otherwise the
    new one counts, and that of the user goes into :func:`kept_folder`.
    """
    stay, aside = [], []
    for file, came in changed.items():
        mine, theirs = old / file, new / file
        there = theirs.is_file()
        if there and is_same_text(theirs, digest(mine)):
            continue
        as_it_came = is_same_text(theirs, came or "") if there else came == ADDED
        kept = as_it_came and _copy(mine, theirs)
        (stay if kept else aside).append(file)
    if stay:
        report.notes.append(f"{name}: your own changes stay ({_listed(stay)})")
    if aside:
        folder = _keep(name, old, aside)
        report.notes.append(
            f"{name}: the new version changed {_listed(aside)} too; yours is kept in "
            f"{folder}"
        )


def put_aside(name: str, old: Path, changed: Iterable[str], report: Report) -> None:
    """Keep the ``changed`` files of a package that is not there any more."""
    if files := list(changed):
        folder = _keep(name, old, files)
        report.notes.append(
            f"{name}: what you changed in it is kept in {folder} ({_listed(files)})"
        )


def _keep(name: str, old: Path, files: list[str]) -> Path:
    folder = kept_folder(name)
    for file in files:
        _copy(old / file, folder / file, must=True)
    logger.info("Changed files are put aside", package=name, folder=str(folder))
    return folder


def _copy(source: Path, target: Path, *, must: bool = False) -> bool:
    """Whether ``source`` could be copied; the new version may have a folder there."""
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.is_dir():
            return False
        shutil.copy2(source, target)
    except OSError:
        if must:
            raise
        return False
    return True


def _listed(files: list[str]) -> str:
    more = len(files) - _NAMED_FILES
    named = ", ".join(files[:_NAMED_FILES])
    return f"{named} +{more}" if more > 0 else named


__all__ = ["ADDED", "carry_over", "changed_files", "kept_folder", "put_aside"]
