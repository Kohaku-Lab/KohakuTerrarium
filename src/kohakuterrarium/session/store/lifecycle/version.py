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
from kohakuterrarium.utils.file.beside import using
from kohakuterrarium.utils.file.path import coerce_fs_path
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

FORMAT_VERSION: int = 4


class SessionFormatError(ValueError):
    """A session format is unreadable, invalid, or unsupported for writing."""


def detect_format_version(path: str | Path) -> int:
    """Return a positive format version; only an absent marker means legacy v1.

    A damaged marker is made up for by the tables the file has filled.
    """
    p = coerce_fs_path(path)
    p.stat()
    try:
        meta = read_strict_session_meta(p, keys=("format_version",))
        value = meta.get("format_version", 1)
        if isinstance(value, str) and re.fullmatch(r"[0-9]+", value):
            value = int(value)
        if type(value) is not int or value < 1:
            raise ValueError(f"Invalid format_version: {value!r}")
        return value
    except ResourceReleaseError:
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
    """Return exact bare and numeric-suffixed archive companions."""
    source = coerce_fs_path(path)
    name = os.path.normcase(source.name)
    bare = source.with_name(lasting_path(name))
    folder, start = bare.parent, bare.name
    pattern = re.compile(re.escape(start) + r"(?:[.-]v([0-9]+))?$")
    try:
        entries = os.listdir(folder)
    except FileNotFoundError:
        return []
    result = []
    for entry in entries:
        name = os.path.normcase(entry)
        # A folder has thousands of files, and hardly any of this session.
        if name.startswith(start) and (match := pattern.fullmatch(name)):
            suffix = int(match[1]) if match[1] is not None else None
            result.append((suffix, folder / entry))
    return result


def require_writable_format(path: str | Path) -> None:
    """Reject an unreadable archive and future members of its archive family."""
    source = coerce_fs_path(path).absolute()
    try:
        source.stat()
    except FileNotFoundError:
        if source.is_symlink():
            raise SessionFormatError(f"Missing session format target: {source}")
    else:
        _require_supported(source, detect_format_version(source))
    families = dict.fromkeys(archive_family(source) + archive_family(source.resolve()))
    for suffix, candidate in families:
        if suffix is not None:
            _require_supported(candidate, suffix)
        if candidate == source:
            continue
        try:
            version = detect_format_version(candidate)
        except (SessionFormatError, ResourceReleaseError) as exc:
            # A damaged companion takes nothing from the file that is opened.
            logger.warning(
                "Session file beside this one unreadable",
                path=str(candidate),
                error=str(exc),
            )
            continue
        _require_supported(candidate, version)


def _require_supported(path: Path, version: int) -> None:
    if version > FORMAT_VERSION:
        raise SessionFormatError(
            f"Session format v{version} at {path} exceeds supported "
            f"format v{FORMAT_VERSION}; upgrade before writing this archive family"
        )
