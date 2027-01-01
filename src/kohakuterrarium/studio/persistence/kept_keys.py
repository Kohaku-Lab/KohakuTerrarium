"""The secrets that the key store has for saved sessions, dropped with the last of them.

Several sessions may use one: forks, copies, and those whose configs are alike.
"""

import threading
from collections.abc import Collection, Iterator
from contextlib import closing
from pathlib import Path

from kohakuterrarium.core.config.secrets.home import (
    drop_kept,
    keep_again,
    kept_names,
    named_in,
)
from kohakuterrarium.session.files import session_key
from kohakuterrarium.session.put_aside.files import DELETED, session_files_in
from kohakuterrarium.session.readonly.view import SessionReadView
from kohakuterrarium.session.resume.staged import STAGING_FOLDER
from kohakuterrarium.session.store.records.secret_rows import is_secret_row
from kohakuterrarium.studio.persistence.viewer.paths import (
    FoundFile,
    listing_folder,
    scan_session_files,
)
from kohakuterrarium.studio.sessions.live.registry import live_sessions
from kohakuterrarium.utils.config_dir import config_path, saved_sessions_dirs
from kohakuterrarium.utils.file.beside import read_beside
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# No name is longer.
_OVERLAP = 64
_lock = threading.Lock()
# The names in a session file as it was with that size and time.
_read: dict[Path, tuple[tuple[int, int], frozenset[str]]] = {}


def keys_of(*paths: Path) -> frozenset[str]:
    """The names of the secrets that the key store has for these files (blocking).

    Of a damaged file those that are found in it.
    """
    return frozenset().union(*(_names_or_found(path) for path in paths))


def drop_unused(names: Collection[str], *gone: Path) -> None:
    """Drop those of ``names`` that no session needs once ``gone`` are deleted (blocking).

    Looked at are all session folders of KT, those of ``gone``, what can still come back
    to them, and every session that is at work. A failure keeps them.
    """
    if not names:
        return
    try:
        with _lock:
            for path in gone:
                _read.pop(path, None)
            _drop_unused(kept_names() & {*names}, gone)
    except Exception as exc:  # noqa: BLE001 - the session is deleted all the same
        logger.warning("keys of a deleted session stay", error=str(exc), exc_info=True)


def _drop_unused(names: set[str], gone: Collection[Path]) -> None:
    if names := _not_used(names, gone):
        dropped = drop_kept(names)
        # Somebody may have begun to use one while the others were looked at.
        for name in names - _not_used(names, gone):
            keep_again(name, dropped[name])
        logger.info("keys of a deleted session dropped", count=len(names))


def _not_used(names: set[str], gone: Collection[Path]) -> set[str]:
    left = {*names}
    deleted = {session_key(path) for path in gone}
    seen: set[Path] = set()
    for found in _sessions(gone):
        if not left:
            break
        if found.path in seen or session_key(found.path) in deleted:
            continue
        seen.add(found.path)
        left -= _as_read(found)
    return left


def _sessions(gone: Collection[Path]) -> Iterator[FoundFile]:
    """Every session file that may use a secret of this computer."""
    folders = [*map(listing_folder, gone), *saved_sessions_dirs()]
    folders += filter(Path.is_dir, (config_path() / STAGING_FOLDER).glob("*"))
    for folder in {folder.resolve() for folder in folders}:
        yield from scan_session_files(folder)
        for path in session_files_in(folder / DELETED):
            yield FoundFile(str(path.parent), path.name, path.stat(), True)
    for row in live_sessions().rows():
        if (path := Path(row["path"])).is_file():
            path = path.resolve()
            yield FoundFile(str(path.parent), path.name, path.stat(), True)


def _as_read(found: FoundFile) -> frozenset[str]:
    """The names in a session file, read again only when it changed."""
    path, stat = found.path, found.stat
    now = (stat.st_mtime_ns, stat.st_size) if stat and not found.in_use else None
    known = _read.get(path)
    if now is not None and known is not None and known[0] == now:
        return known[1]
    read = _names_or_found(path)
    if now is not None:
        _read[path] = now, read
    return read


def _names_or_found(path: Path) -> frozenset[str]:
    """The names in a file; when it is damaged, those that are found in it."""
    if not path.exists():
        return frozenset()
    try:
        return _names_in(path)
    except Exception as exc:  # noqa: BLE001 - it may be mended
        logger.info("session searched for its keys", path=str(path), error=str(exc))
        return _found_in_bytes(path)


def _names_in(path: Path) -> frozenset[str]:
    view = SessionReadView(path)
    try:
        rows = [
            value
            for table in ("meta", "state")
            for _key, value in view.items(table, wanted=is_secret_row)
        ]
    finally:
        view.close()
    return named_in(rows)


def _found_in_bytes(path: Path) -> frozenset[str]:
    found, last = set(), ""
    for file in (path, path.with_name(f"{path.name}-wal")):
        if not file.is_file():
            continue
        with closing(read_beside(file)) as pieces:
            for piece in pieces:
                last = last[-_OVERLAP:] + piece.decode("latin-1")
                found |= named_in(last)
    return frozenset(found)


__all__ = ["drop_unused", "keys_of"]
