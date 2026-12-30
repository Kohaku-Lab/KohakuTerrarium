"""Which session a file path stands for, and which file that session is in now.

A session that is continued in a newer format goes on in a new file beside the old
one, ``name.kohakutr`` in ``name.kohakutr-v4``. Whoever keeps the path of a session
keeps :func:`kept_path` and opens what ``session.resume.target.current_file`` gives.

A folder may have two names, as a home behind a link and that of an Android app have, and
``SessionStore.path`` is spelled as whoever opened it did. ``SessionStore.kept_path`` is
the same for all of them and is looked up once, at the opening. Two that are kept are
compared as they are. A path from elsewhere, such as from the user or a list of a folder,
is compared with :func:`session_key` or :func:`same_session`. What was saved is made a
:func:`kept_path` when it is read. Only :func:`lasting_path` leaves the disk alone.

Formats 2 and 3 end in ``.vN``. KT 2.2 refuses a session with a ``.vN`` it does not
know beside it, and takes no notice of ``-vN``.
"""

import os
import re
from pathlib import Path

from kohakuterrarium.utils.file.look import file_key, once
from kohakuterrarium.utils.file.path import real_path
from kohakuterrarium.utils.file.versioned import lasting_path, version_in_name

_FIRST_WITH_DASH = 4
_FILE = r"\.(?:kohakutr|kt)(?:[.-]v[0-9]+)?"
_FILE_RE = re.compile(_FILE + r"\Z")
_FAMILY_RE = re.compile(rf"(.+?{_FILE})(?=\Z|[.-])", re.IGNORECASE)
_DATABASE_RE = re.compile(
    _FILE + r"(?:\.drives)?(?:-(?:wal|shm|journal))?\Z", re.IGNORECASE
)


def is_session_file_name(name: str) -> bool:
    """Return whether a file name has a supported session-file form.

    Locks, Drive stores and SQLite sidecars of a session are companions, not
    session files, whether or not the session file is versioned.
    """
    return _FILE_RE.search(name) is not None


def session_file_of(name: str) -> str | None:
    """The session file that the file ``name`` is, or lies beside; None for another one."""
    match = _FAMILY_RE.match(name)
    return match[1] if match else None


def is_session_database(name: str) -> bool:
    """Whether a file is a session, its Drives, or what SQLite keeps beside either.

    A bare ``.kt`` is not taken for one, as Kotlin source ends in it too.
    """
    return not name.lower().endswith(".kt") and _DATABASE_RE.search(name) is not None


def normalize_session_stem(path: str | Path) -> str:
    """Return the logical session name without format or legacy suffixes."""
    return stem_of_name(os.path.basename(path))


def stem_of_name(name: str) -> str:
    """:func:`normalize_session_stem` of a file name without a folder."""
    if name.endswith(".kohakutr"):
        return name[: -len(".kohakutr")]
    if name.endswith(".kt"):
        return name[: -len(".kt")]
    if found := re.search(r"\.(?:kohakutr|kt)[.-]v", name):
        return name[: found.start()]
    return os.path.splitext(name)[0]


def session_key(path: str | Path) -> str:
    """The same text for every spelling and every format of one session file."""
    return lasting_path(file_key(path))


def kept_path(path: str | Path) -> str:
    """The one name under which KT keeps the session with that file; "" for none.

    One that is not whole, or of another system, stays as it is. Of several paths into
    one folder that is looked at once, see ``utils.file.look``.
    """
    whole = Path(path)
    if not whole.is_absolute():
        return lasting_path(path)
    above = whole.parent
    folder = once(("folder of", str(above)), lambda: real_path(above))
    return lasting_path(folder / whole.name)


def same_session(one: str | Path, other: str | Path) -> bool:
    """Whether two paths stand for one session."""
    return str(one) == str(other) or session_key(one) == session_key(other)


def name_with_version(name: str, version: int) -> str:
    """The name of the ``version`` file of the session file ``name``."""
    dash = "-" if version >= _FIRST_WITH_DASH else "."
    return f"{lasting_path(name)}{dash}v{version}"


def changed_at(path: Path) -> float:
    """When the session at ``path`` was last written to, also by who has it open now."""
    return once(("changed", str(path)), lambda: _changed_at(path))


def _changed_at(path: Path) -> float:
    best = path.stat().st_mtime
    try:
        beside = os.stat(f"{path}-wal")
    except OSError:
        return best
    return max(best, beside.st_mtime) if beside.st_size else best


def newest_sessions(folder: Path) -> list[Path]:
    """The file in use of every session in ``folder``, the last changed one first."""
    with os.scandir(folder) as entries:
        listed = {entry.name: entry for entry in entries}
    found: dict[str, str] = {}
    for name, entry in listed.items():
        if not is_session_file_name(name) or not entry.is_file():
            continue
        known = found.setdefault(lasting_path(name), name)
        if version_in_name(name) > version_in_name(known):
            found[lasting_path(name)] = name
    changed: dict[Path, float] = {}
    for name in found.values():
        path = folder / name
        # The folder knows the time of a file that nobody has open.
        told = None if f"{name}-wal" in listed else listed[name].stat().st_mtime
        changed[path] = (
            changed_at(path)
            if told is None
            else once(("changed", str(path)), lambda told=told: told)
        )
    return sorted(changed, key=changed.get, reverse=True)


__all__ = [
    "changed_at",
    "is_session_database",
    "is_session_file_name",
    "kept_path",
    "lasting_path",
    "name_with_version",
    "newest_sessions",
    "normalize_session_stem",
    "same_session",
    "session_key",
    "stem_of_name",
    "version_in_name",
]
