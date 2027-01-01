"""Session format detection and fail-closed writable admission (blocking I/O)."""

import os
import re
from pathlib import Path

from kohakuterrarium.session.files import lasting_path
from kohakuterrarium.session.readonly.metadata import (
    MetaDecodeError,
    read_strict_session_meta,
)
from kohakuterrarium.session.occupancy.gate import ResourceReleaseError
from kohakuterrarium.session.vault.handles import dispose
from kohakuterrarium.session.vault.read import open_read_table_or_absent
from kohakuterrarium.utils.file.atomic import patiently
from kohakuterrarium.utils.file.beside import using
from kohakuterrarium.utils.file.path import coerce_fs_path
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

FORMAT_VERSION: int = 4
# What a session file may end in: the formats of today, and of many a KT to come.
_COMPANIONS = [(None, "")] + [
    (version, f"{sign}v{version}")
    for version in range(1, FORMAT_VERSION + 17)
    for sign in ".-"
]


# So often one that was put in the place of a deleted file is read again.
_TRIES = 3


class SessionFormatError(ValueError):
    """A session format is unreadable, invalid, or unsupported for writing."""


def detect_format_version(path: str | Path) -> int:
    """Return a positive format version; only an absent marker means legacy v1.

    A damaged marker is made up for by the tables the file has filled. Raises
    ``FileNotFoundError`` when there is no file, also when it was deleted meanwhile.
    """
    p = coerce_fs_path(path)
    p.stat()
    try:
        # Windows refuses one that is deleted while a program still has it open.
        meta = patiently(lambda: read_strict_session_meta(p, keys=("format_version",)))
        value = meta.get("format_version", 1)
        if isinstance(value, str) and re.fullmatch(r"[0-9]+", value):
            value = int(value)
        if type(value) is not int or value < 1:
            raise ValueError(f"Invalid format_version: {value!r}")
        return value
    except (ResourceReleaseError, FileNotFoundError):
        raise
    except MetaDecodeError:
        return format_of_tables(p)
    except Exception as exc:
        raise SessionFormatError(f"Cannot read session format at {p}: {exc}") from exc


def format_of_tables(path: Path) -> int:
    """The format of a file by the tables that only this format or a later one fills."""
    if _has_rows(path, "messages") or not _has_rows(path, "conversation"):
        return 4
    return 3 if _has_rows(path, "event_paths") else 2


def _has_rows(path: Path, table: str) -> bool:
    with using(path):
        found = open_read_table_or_absent(path, table, snapshot=True)
        try:
            return any(True for _ in found.keys(limit=1))
        finally:
            dispose(found)


def archive_family(path: str | Path) -> list[tuple[int | None, Path]]:
    """The files of the session at ``path`` in every format, each with its number.

    They are asked for by name: a folder may have the files of thousands of sessions.
    """
    bare = lasting_path(coerce_fs_path(path))
    return [
        (version, Path(bare + ending))
        for version, ending in _COMPANIONS
        if os.path.lexists(bare + ending)
    ]


def require_writable_format(path: str | Path) -> None:
    """Reject an unreadable archive and future members of its archive family."""
    source = coerce_fs_path(path).absolute()
    if (found := _format_now(source)) is not None:
        _require_supported(source, found)
    families = dict.fromkeys(
        member
        for path in dict.fromkeys((source, source.resolve()))
        for member in archive_family(path)
    )
    for suffix, candidate in families:
        if suffix is not None:
            _require_supported(candidate, suffix)
        if candidate == source:
            continue
        try:
            version = detect_format_version(candidate)
        except FileNotFoundError:
            continue
        except (SessionFormatError, ResourceReleaseError) as exc:
            # A damaged companion takes nothing from the file that is opened.
            logger.warning(
                "Session file beside this one unreadable",
                path=str(candidate),
                error=str(exc),
            )
            continue
        _require_supported(candidate, version)


def _format_now(source: Path) -> int | None:
    """The format of ``source``; None when no file is there.

    Whoever made it may give it up while it is read, and another one may come then: a
    failure counts for a file that stood still.
    """
    for left in reversed(range(_TRIES)):
        was = _stand(source)
        try:
            return detect_format_version(source)
        except (FileNotFoundError, SessionFormatError, ResourceReleaseError) as error:
            if not os.path.lexists(source):
                return None
            if not source.exists():
                raise SessionFormatError(
                    f"Missing session format target: {source}"
                ) from error
            if not left or _stand(source) == was:
                raise
    return None


def _stand(path: Path) -> tuple[int, ...] | None:
    """Which file is at ``path``, and when it was last touched; None for none."""
    try:
        found = os.stat(path)
    except OSError:
        return None
    return found.st_dev, found.st_ino, found.st_ctime_ns, found.st_mtime_ns


def _require_supported(path: Path, version: int) -> None:
    if version > FORMAT_VERSION:
        raise SessionFormatError(
            f"Session format v{version} at {path} exceeds supported "
            f"format v{FORMAT_VERSION}; upgrade before writing this archive family"
        )
