"""Which session a file path stands for, and which file that session is in now.

A session that is continued in a newer format goes on in a new file beside the old
one, ``name.kohakutr`` in ``name.kohakutr-v4``. Whoever keeps the path of a session
keeps :func:`lasting_path`, compares with :func:`session_key` or
:func:`same_session`, and opens what ``session.resume.target.current_file`` gives.

Formats 2 and 3 end in ``.vN``. KT 2.2 refuses a session with a ``.vN`` it does not
know beside it, and takes no notice of ``-vN``.
"""

import re
from pathlib import Path

from kohakuterrarium.utils.file.look import file_key

_FIRST_WITH_DASH = 4
_VERSION_RE = re.compile(r"(?:(?<=\.kohakutr)|(?<=\.kt))[.-]v([0-9]+)\Z", re.IGNORECASE)
_FILE = r"\.(?:kohakutr|kt)(?:[.-]v[0-9]+)?"
_FILE_RE = re.compile(_FILE + r"\Z")
_DATABASE_RE = re.compile(
    _FILE + r"(?:\.drives)?(?:-(?:wal|shm|journal))?\Z", re.IGNORECASE
)


def is_session_file_name(name: str) -> bool:
    """Return whether a file name has a supported session-file form.

    Locks, Drive stores and SQLite sidecars of a session are companions, not
    session files, whether or not the session file is versioned.
    """
    return _FILE_RE.search(name) is not None


def is_session_database(name: str) -> bool:
    """Whether a file is a session, its Drives, or what SQLite keeps beside either.

    A bare ``.kt`` is not taken for one, as Kotlin source ends in it too.
    """
    return not name.lower().endswith(".kt") and _DATABASE_RE.search(name) is not None


def normalize_session_stem(path: Path) -> str:
    """Return the logical session name without format or legacy suffixes."""
    name = path.name
    if name.endswith(".kohakutr"):
        return name[: -len(".kohakutr")]
    if name.endswith(".kt"):
        return name[: -len(".kt")]
    if found := re.search(r"\.(?:kohakutr|kt)[.-]v", name):
        return name[: found.start()]
    return path.stem


def lasting_path(path: str | Path) -> str:
    """The path that stays the same for a session when its format changes.

    There need not be a file of that name; ``current_file`` finds the real one.
    """
    return _VERSION_RE.sub("", str(path))


def session_key(path: str | Path) -> str:
    """The same text for every spelling and every format of one session file."""
    return lasting_path(file_key(path))


def same_session(one: str | Path, other: str | Path) -> bool:
    """Whether two paths stand for one session."""
    return str(one) == str(other) or session_key(one) == session_key(other)


def version_in_name(path: Path) -> int:
    """The number a session file carries in its name, 0 for one without."""
    match = _VERSION_RE.search(path.name)
    return int(match[1]) if match else 0


def name_with_version(name: str, version: int) -> str:
    """The name of the ``version`` file of the session file ``name``."""
    dash = "-" if version >= _FIRST_WITH_DASH else "."
    return f"{lasting_path(name)}{dash}v{version}"


def newest_sessions(folder: Path) -> list[Path]:
    """The file in use of every session in ``folder``, the last changed one first."""
    found: dict[str, Path] = {}
    for path in folder.iterdir():
        if not is_session_file_name(path.name) or not path.is_file():
            continue
        known = found.setdefault(lasting_path(path), path)
        if version_in_name(path) > version_in_name(known):
            found[lasting_path(path)] = path
    return sorted(found.values(), key=lambda p: p.stat().st_mtime, reverse=True)


__all__ = [
    "is_session_database",
    "is_session_file_name",
    "lasting_path",
    "name_with_version",
    "newest_sessions",
    "normalize_session_stem",
    "same_session",
    "session_key",
    "version_in_name",
]
