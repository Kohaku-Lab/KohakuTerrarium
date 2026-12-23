"""Which saved sessions somebody in this process keeps for itself, as a Gem does."""

import os
from collections.abc import Collection
from pathlib import Path
from typing import Any

from kohakuterrarium.session.readonly.view import SessionReadView
from kohakuterrarium.session.vault.read import wal_path
from kohakuterrarium.studio.persistence.viewer.paths import normalize_session_stem
from kohakuterrarium.studio.sessions.live.tracking import kept_by, kept_files
from kohakuterrarium.utils.file.look import file_key, stat_of

# What a file said about its start, and the state of the file then.
_read: dict[str, tuple[tuple, Any]] = {}


def _started_by(path: Path, key: str) -> Any:
    """``started_by`` of a session file, which is opened again only when it changed."""
    state = _state(path)
    known = _read.get(key)
    if known is None or known[0] != state:
        with SessionReadView(path) as reader:
            known = state, reader.get("meta", "started_by")
        _read[key] = known
    return known[1]


def _state(path: Path) -> tuple:
    return tuple(
        found and (found.st_ino, found.st_size, found.st_mtime_ns)
        for found in (stat_of(path), stat_of(wal_path(path)))
    )


def kept_names(
    session_dir: str | Path, *, but: Collection[str] = ()
) -> dict[str, dict[str, str]]:
    """The saved name of each kept session in the folder, and who keeps it.

    The files whose ``file_key`` is in ``but`` are left out unopened.
    """
    names = {}
    here = file_key(session_dir)
    for path, by in kept_files():
        key = file_key(path)
        if key in but or os.path.dirname(key) != here:
            continue
        keeper: dict[str, str] | None = by
        try:
            keeper = kept_by(path, _started_by(path, key), key=key)
        except Exception:  # noqa: BLE001 - it is just being loaded, by its keeper
            pass
        if keeper is not None:
            names[normalize_session_stem(path)] = keeper
    return names


__all__ = ["kept_names"]
