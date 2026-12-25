"""The key with which this KT seals what it ran, and the sessions older than the key.

Both are in the file ``own_sessions.json`` of the KT home. It is made at the first
start of a KT that seals: the session files that are there then are its own.
"""

import hashlib
import hmac
import json
import os
import secrets
import tempfile
import threading
from collections.abc import Iterable
from contextlib import suppress
from pathlib import Path
from typing import Any

from kohakuterrarium.session.files import is_session_file_name, lasting_path
from kohakuterrarium.session.store.lifecycle.version import archive_family
from kohakuterrarium.utils.config_dir import (
    MIRRORED_SESSIONS,
    config_dir,
    config_path,
    saved_sessions_dirs,
)
from kohakuterrarium.utils.file.atomic import read_json
from kohakuterrarium.utils.file.private import write_private_text
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

FILE = "own_sessions.json"
# Under what a seal of a creature with limits is made: it holds under limits only.
_LIMITED = "limited"

_lock = threading.Lock()
# By KT home: how its file was when it was read, and what it says.
_read: dict[str, tuple[Any, dict[str, Any]]] = {}


def look_first() -> None:
    """Have the sessions that are there now count as own, once for a KT home.

    Whoever puts a session into the folder calls this before (blocking).
    """
    with _lock:
        _known()


def seal(fingerprint: str, *, limited: bool = False) -> str:
    """What this KT writes beside the fingerprint of a part that it ran."""
    said = f"{_LIMITED if limited else ''}:{fingerprint}".encode()
    with _lock:
        key = bytes.fromhex(_known()["key"])
    return hmac.new(key, said, hashlib.sha256).hexdigest()[:32]


def is_sealed(fingerprint: str, seals: Any, *, limited: bool = False) -> bool:
    """Whether one of ``seals`` is of this KT; ``limited`` for a user with limits."""
    given = {one for one in seals if isinstance(one, str)} if _is_list(seals) else set()
    kinds = (False, True) if limited else (False,)
    return bool(given) and any(seal(fingerprint, limited=one) in given for one in kinds)


def is_older(path: str | Path) -> bool:
    """Whether the session of a file was here before the key was."""
    with _lock:
        marks = _known()["older"].get(_name(path)) or ()
    now = [mark for _version, file in archive_family(path) if (mark := _mark(file))]
    return any(_is_same(known, one) for known in marks for one in now)


def goes_on_as(source: str | Path, target: str | Path) -> None:
    """Have ``target``, which KT made of ``source``, count as that one does."""
    if not is_older(source) or (mark := _mark(Path(target))) is None:
        return
    with _lock:
        known = _known()
        marks = known["older"].setdefault(_name(target), [])
        marks.append(mark)
        _write(known)


def forget(path: str | Path) -> None:
    """A session that comes to ``path`` has nothing to do with an older one there."""
    with _lock:
        known = _known()
        if known["older"].pop(_name(path), None) is not None:
            _write(known)


def _is_list(value: Any) -> bool:
    return isinstance(value, (list, tuple))


def _name(path: str | Path) -> str:
    return os.path.normcase(lasting_path(Path(path).name))


def _mark(file: Path) -> list[int] | None:
    """The number of a file on its disk, its size and when it was written."""
    try:
        found = file.stat()
    except OSError:
        return None
    return [found.st_ino, found.st_size, found.st_mtime_ns]


def _is_same(known: list[int], now: list[int]) -> bool:
    return known == now or bool(known[0] and known[0] == now[0]) or known[1:] == now[1:]


def _known() -> dict[str, Any]:
    """What the file says, which is made when there is none."""
    file = config_path() / FILE
    held = _read.get(str(file))
    now = _mark(file)
    if held is not None and held[0] == now:
        return held[1]
    if now is None:
        _make(file)
        now = _mark(file)
    try:
        said = read_json(file)
        said = {"key": bytes.fromhex(said["key"]).hex(), "older": dict(said["older"])}
    except (OSError, ValueError, KeyError, TypeError) as exc:
        logger.warning("Own sessions cannot be told apart", error=str(exc))
        # Without its file the key holds while this process runs.
        said = held[1] if held else {"key": secrets.token_hex(32), "older": {}}
    _read[str(file)] = now, said
    return said


def _make(file: Path) -> None:
    """Make the file whole at once; one that another process makes first stays."""
    said = {"key": secrets.token_hex(32), "older": _there_now()}
    try:
        config_dir()
        handle, made = tempfile.mkstemp(prefix=f"{FILE}.", dir=file.parent)
        try:
            with os.fdopen(handle, "w", encoding="utf-8") as out:
                json.dump(said, out)
            _put(made, file)
        finally:
            with suppress(OSError):
                os.unlink(made)
    except FileExistsError:
        return
    except OSError as exc:
        logger.warning("Own sessions cannot be noted", error=str(exc))


def _put(made: str, file: Path) -> None:
    """Give ``made`` the name ``file``, which raises when something has it."""
    if os.name == "nt":
        os.rename(made, file)
        return
    try:
        os.link(made, file)
    except FileExistsError:
        raise
    except OSError:
        # A disk without links; nobody reads the file before it is whole there.
        if file.exists():
            raise FileExistsError(file) from None
        os.replace(made, file)


def _there_now() -> dict[str, list[list[int]]]:
    found: dict[str, list[list[int]]] = {}
    for file in _files(saved_sessions_dirs()):
        if mark := _mark(file):
            found.setdefault(_name(file), []).append(mark)
    return found


def _files(folders: Iterable[Path]) -> Iterable[Path]:
    for folder in folders:
        for one in (folder, folder / MIRRORED_SESSIONS):
            with suppress(OSError):
                for entry in os.scandir(one):
                    if is_session_file_name(entry.name):
                        yield Path(entry.path)


def _write(known: dict[str, Any]) -> None:
    file = config_path() / FILE
    try:
        write_private_text(file, json.dumps(known))
        _read[str(file)] = _mark(file), known
    except OSError as exc:
        logger.warning("Own sessions cannot be noted", error=str(exc))


__all__ = [
    "FILE",
    "forget",
    "goes_on_as",
    "is_older",
    "is_sealed",
    "look_first",
    "seal",
]
