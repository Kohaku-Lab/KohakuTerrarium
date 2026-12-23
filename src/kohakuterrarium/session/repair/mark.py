"""Tell cheaply whether a file is still as it was."""

import os
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from kohakuterrarium.session.vault.read import wal_path

FileMark = list[int]
# In a converted file: for each older file of the session, by its name, its mark and how
# many events it had. When an older KT added more later, ``kept`` names the copy made of
# it and ``taken`` has how many events there were at the conversion.
SOURCE_KEY = "converted_from"


def source_record(source: Path, ends: Mapping[str, int]) -> dict:
    """What a converted file keeps of the older ``source``, which has ``ends`` events."""
    return {"mark": file_mark(source), "events": dict(ends)}


def taken_events(record: Mapping[str, Any]) -> dict[str, int]:
    """How many events of each namespace the conversion took from an older file."""
    return record.get("taken") or record.get("events") or {}


def mark_of(stat: os.stat_result, wal: int = 0) -> FileMark:
    """The mark of a file with this ``stat`` and ``wal`` bytes of write-ahead data."""
    return [stat.st_size, stat.st_mtime_ns, wal]


def file_mark(path: Path) -> FileMark | None:
    """The mark of ``path`` as it is now; None when it is not there."""
    try:
        stat = path.stat()
    except OSError:
        return None
    return mark_of(stat, wal_bytes(path))


def wal_bytes(path: Path) -> int:
    """How much write-ahead data lies beside ``path``."""
    try:
        return wal_path(path).stat().st_size
    except OSError:
        return 0
