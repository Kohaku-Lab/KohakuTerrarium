"""The key with which this KT seals what it ran, and the sessions older than the key.

Both are in the file ``own_sessions.json`` of the KT home. It is made at the first
start of a KT that seals: the session files that are there then are its own if an
earlier KT was used with this home. In a new one they were brought there.

A KT that does not seal may be used again later, or have saved sessions in other folders.
Its log files in the KT home name each session it made, which no session file can do.

A seal also says whose it is. The sessions of an account lie in its own folder,
``users/<number>`` of the KT home; every other session is of the owner of the KT, whose
number is empty. A seal of an earlier KT names nobody and counts for whoever the session
belongs to.
"""

import hashlib
import hmac
import json
import os
import re
import secrets
import tempfile
import threading
from collections.abc import Iterable
from contextlib import suppress
from pathlib import Path
from typing import Any

from kohakuterrarium.session.files import is_session_file_name, lasting_path
from kohakuterrarium.utils.config_dir import (
    MIRRORED_SESSIONS,
    OWN_SESSIONS,
    config_dir,
    config_path,
    saved_sessions_dirs,
)
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.file.atomic import read_json
from kohakuterrarium.utils.file.private import write_private_text
from kohakuterrarium.utils.logging import get_logger, log_dir
from kohakuterrarium.utils.process.identity import created_at

archive_family = deferred(
    "kohakuterrarium.session.store.lifecycle.version:archive_family"
)

logger = get_logger(__name__)

FILE = OWN_SESSIONS
# In a home that no KT was used with: what an installer and the app put there before
# KT itself starts, and the folders of the sessions.
_NEW_HOME = {"app-settings.json", "app.log", "run", "runtime", "sessions", "users"}
_LAUNCHER_LOG = "launcher.log"
# Under what a seal of a creature with limits is made: it holds under limits only.
_LIMITED = "limited"
_NUMBER = re.compile(r"\d+")
# The line about a new session file in the log of every KT.
_MADE = re.compile(
    rb"\[[\d:]+\] \[[^\]]*session\.autosession\] \[INFO\] Session store minted "
    rb"\[.*?path=(.+), fresh=True\]\s*"
)
_MADE_WORDS = b"Session store minted"

_lock = threading.Lock()
# By KT home: how its file was when it was read, and what it says.
_read: dict[str, tuple[Any, dict[str, Any]]] = {}
# By log file: how it was when it was read, and the sessions it names.
_logged: dict[str, tuple[list[int], frozenset[str]]] = {}


def look_first() -> None:
    """Have the sessions that are there now count as own, once for a KT home.

    Whoever puts a session into the folder calls this before (blocking).
    """
    with _lock:
        _known()


def whose(path: str | Path) -> str:
    """The number of the account that the session at ``path`` belongs to, or ""."""
    users = os.path.realpath(config_path() / "users")
    try:
        inside = Path(os.path.realpath(path)).relative_to(users)
    except ValueError:
        return ""
    number = inside.parts[0] if len(inside.parts) > 1 else ""
    return number if _NUMBER.fullmatch(number) else ""


def seal(fingerprint: str, *, owner: str | None = "", limited: bool = False) -> str:
    """What this KT writes for ``owner`` beside the fingerprint of a part that it ran.

    With None it names nobody, as an earlier KT wrote it.
    """
    under = f"{_LIMITED if limited else ''}{'' if owner is None else f'@{owner}'}"
    said = f"{under}:{fingerprint}".encode()
    with _lock:
        key = bytes.fromhex(_known()["key"])
    return hmac.new(key, said, hashlib.sha256).hexdigest()[:32]


def is_sealed(
    fingerprint: str, seals: Any, *, owner: str = "", limited: bool = False
) -> bool:
    """Whether this KT made one of ``seals`` for ``owner``.

    ``limited`` is for a user with limits.
    """
    given = {one for one in seals if isinstance(one, str)} if _is_list(seals) else set()
    kinds = (False, True) if limited else (False,)
    return bool(given) and any(
        seal(fingerprint, owner=who, limited=one) in given
        for who in (owner, None)
        for one in kinds
    )


def is_older(path: str | Path) -> bool:
    """Whether the session of a file was here before the key was, or a KT made it here
    that does not seal."""
    with _lock:
        known = _known()
        if _place(path) in known["made"]:
            return True
        marks = known["older"].get(_name(path)) or ()
    now = [mark for _version, file in archive_family(path) if (mark := _mark(file))]
    return any(_is_same(known, one) for known in marks for one in now)


def was_made_here(path: str | Path) -> bool:
    """Whether a log of this KT home names the session of a file as made here (blocking).

    It is for a session without seals: every other one says by them whose it is.
    """
    place = _place(path)
    with _lock:
        known = _known()
        if place in known["brought"] or place not in _made_by_logs():
            return False
        known["made"].append(place)
        _write(known)
    return True


def goes_on_as(source: str | Path, target: str | Path) -> None:
    """Have ``target``, which KT made of ``source`` for the same user, count as it does."""
    if whose(source) != whose(target) or not is_older(source):
        return
    if (mark := _mark(Path(target))) is None:
        return
    with _lock:
        known = _known()
        marks = known["older"].setdefault(_name(target), [])
        marks.append(mark)
        _write(known)


def forget(path: str | Path) -> None:
    """A session that comes to ``path`` has nothing to do with an older one there."""
    with _lock:
        known, place = _known(), _place(path)
        if place in known["made"] or place in _made_by_logs():
            known["made"] = [one for one in known["made"] if one != place]
            known["brought"] = [*{*known["brought"], place}]
            _write(known)
        marks = known["older"].pop(_name(path), None)
        if marks is None:
            return
        if kept := [one for one in marks if _is_elsewhere(one, path)]:
            known["older"][_name(path)] = kept
        _write(known)


def _is_elsewhere(mark: list[int], path: str | Path) -> bool:
    """Whether ``mark`` is that of a session called like ``path`` in another folder."""
    here = Path(path)
    beside = [folder / here.name for folder in saved_sessions_dirs()]
    files = [
        file
        for one in beside
        if one.parent != here.parent
        for _version, file in archive_family(one)
    ]
    return any(_is_same(mark, now) for file in files if (now := _mark(file)))


def _is_list(value: Any) -> bool:
    return isinstance(value, (list, tuple))


def _name(path: str | Path) -> str:
    return os.path.normcase(lasting_path(Path(path).name))


def _place(path: str | Path) -> str:
    """Where a session lies, without a look at the disk: it may be one that is away."""
    return os.path.normcase(os.path.abspath(lasting_path(path)))


def _made_by_logs() -> set[str]:
    """The places of the sessions that the log files name; each is read once as it is."""
    found: set[str] = set()
    try:
        files = [Path(entry.path) for entry in os.scandir(log_dir())]
    except OSError:
        return found
    for file in files:
        if (now := _mark(file)) is None:
            continue
        held = _logged.get(str(file))
        if held is None or held[0] != now:
            held = _logged[str(file)] = now, frozenset(_made_in(file))
        found |= held[1]
    return found


def _made_in(log: Path) -> Iterable[str]:
    with suppress(OSError), log.open("rb") as lines:
        for line in lines:
            if _MADE_WORDS in line and (made := _MADE.fullmatch(line)):
                path = made[1].decode("utf-8", "replace")
                if os.path.isabs(path):
                    yield _place(path)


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
        said = {
            "key": bytes.fromhex(said["key"]).hex(),
            "older": dict(said["older"]),
            "made": list(said.get("made") or ()),
            "brought": list(said.get("brought") or ()),
        }
    except (OSError, ValueError, KeyError, TypeError) as exc:
        logger.warning("Own sessions cannot be told apart", error=str(exc))
        # Without its file the key holds while this process runs.
        said = held[1] if held else _said()
    _read[str(file)] = now, said
    return said


def _said(
    older: dict[str, list[list[int]]] | None = None, made: Iterable[str] = ()
) -> dict[str, Any]:
    """A new key, with the sessions that are older than it."""
    key = secrets.token_hex(32)
    return {"key": key, "older": older or {}, "made": sorted(made), "brought": []}


def _make(file: Path) -> None:
    """Make the file whole at once; one that another process makes first stays."""
    said = _said(_there_now(), _made_by_logs())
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


def _was_used(home: Path) -> bool:
    """Whether something in ``home`` tells of a KT that ran before this process.

    Yes as well where the system does not say when this process began.
    """
    if (created := created_at(os.getpid())) is None:
        return True
    started = created.timestamp()

    def is_before(entry: os.DirEntry) -> bool:
        if entry.is_dir():
            with os.scandir(entry.path) as inside:
                return any(is_before(one) for one in inside if one.is_file())
        is_ours = entry.name.startswith(_LAUNCHER_LOG)
        return not is_ours and entry.stat().st_mtime < started

    try:
        with os.scandir(home) as found:
            return any(is_before(one) for one in found if one.name not in _NEW_HOME)
    except FileNotFoundError:
        return False
    except OSError as exc:
        logger.warning("Home of KT not looked through", error=str(exc))
        return True


def _there_now() -> dict[str, list[list[int]]]:
    found: dict[str, list[list[int]]] = {}
    if not _was_used(config_path()):
        return found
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
    "was_made_here",
    "whose",
]
