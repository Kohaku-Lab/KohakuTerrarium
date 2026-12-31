"""Resolve the per-user config directory.

Single source of truth: ``KT_CONFIG_DIR`` env var overrides the
default ``~/.kohakuterrarium``.  Every caller that needs to read
or write under the user's config root should go through
:func:`config_dir` so:

1. Tests get isolation via ``monkeypatch.setenv("KT_CONFIG_DIR", ...)``
   without touching the real user state on disk.
2. Operators can re-home the config tree (e.g. into a managed
   network share) without code changes.

The directory is created on first read so callers can safely build
paths under it.
"""

import errno
import os
import re
import shlex
from collections.abc import Callable
from pathlib import Path
from typing import Literal

from kohakuterrarium.errors import NoHomeError
from kohakuterrarium.utils.file.look import is_dir, resolved
from kohakuterrarium.utils.file.path import coerce_fs_path

_DEFAULT = "~/.kohakuterrarium"
# What a shell of Windows takes as it is.
_PLAIN = re.compile(r"[\w.:\\/~-]+")

# Whose texts these are: a worker's are read on the host, whose folder it does not know.
_place = "terminal"
_FOLDER_HINT = "For FOLDER, name the folder this server was started with."


def config_path() -> Path:
    """Return where the user config directory is, without creating it.

    Honors the ``KT_CONFIG_DIR`` environment variable; falls back to
    ``~/.kohakuterrarium``.  Always returns an absolute :class:`Path`. The home of a
    user without one, as in a container, is the root folder, where Docker puts it too.
    """
    raw = os.environ.get("KT_CONFIG_DIR") or _DEFAULT
    try:
        path = coerce_fs_path(raw)
    except RuntimeError:
        path = Path(os.sep, Path(_DEFAULT).name)
    if not path.is_absolute():
        # A relative override would otherwise be created under whatever the
        # working directory happens to be, and move with it.
        path = Path(os.path.abspath(path))
    return path


def own_home() -> str:
    """Return the config directory when it is not the usual one, else an empty text."""
    path = str(config_path())
    try:
        usual = str(coerce_fs_path(_DEFAULT))
    except RuntimeError:
        return path
    return "" if os.path.normcase(path) == os.path.normcase(usual) else path


def with_home(command: str) -> str:
    """Return a ``kt`` command as it works in any terminal: with ``--home-dir`` if needed."""
    home = own_home()
    if not home:
        return command
    if os.name != "nt":
        home = shlex.quote(home)
    elif not _PLAIN.fullmatch(home):
        home = f'"{home}"'
    return f"{command} --home-dir {home}"


def for_strangers(command: str) -> tuple[str, str]:
    """Return a ``kt`` command for readers who may not learn the folders of the server.

    With it a sentence about the word that stands for the folder, or an empty text.
    """
    if not own_home():
        return command, ""
    return f"{command} --home-dir FOLDER", _FOLDER_HINT


def speaks_from(place: Literal["server", "worker"]) -> Callable[[], None]:
    """Say what this process is, for :func:`to_run`; the result undoes it."""
    global _place
    before, _place = _place, place

    def undo() -> None:
        global _place
        _place = before

    return undo


def for_reader(command: str) -> tuple[str, str]:
    """Return a ``kt`` command for whoever reads the texts of this process, and a hint.

    The hint is empty unless a word stands for the folder, as in :func:`for_strangers`.
    """
    if _place == "server":
        return for_strangers(command)
    return (with_home(command) if _place == "terminal" else command), ""


def to_run(command: str, quote: str = "") -> str:
    """Return a ``kt`` command for a message, as its reader has to type it.

    Of a server with a folder of its own the reader learns the option and not the path.
    """
    command, hint = for_reader(command)
    return f"{quote}{command}{quote}" + (f" ({hint.rstrip('.')})" if hint else "")


def server_run_dir() -> Path:
    """Return where the background server keeps ``web.pid``, ``web.json`` and ``web.log``.

    ``KT_SERVER_RUN_DIR`` names it for a server whose config directory differs
    from the one of the command that started it. The directory is not created.
    """
    explicit = os.environ.get("KT_SERVER_RUN_DIR")
    return coerce_fs_path(explicit) if explicit else config_path() / "run"


# In the folder of the saved sessions: a host's copies of those other machines run.
MIRRORED_SESSIONS = "mirror"
# In the KT home: the key of this KT, and which sessions are older than it.
OWN_SESSIONS = "own_sessions.json"
# In the run folder, held while a background server is being started.
START_LOCK = "start.lock"


def saved_sessions_dir() -> Path:
    """Return where sessions are saved; ``KT_SESSION_DIR`` names another place."""
    explicit = os.environ.get("KT_SESSION_DIR")
    return coerce_fs_path(explicit) if explicit else config_dir() / "sessions"


def saved_sessions_dirs() -> list[Path]:
    """Return where sessions are saved: the folder of KT itself and that of each account."""
    accounts = sorted((config_path() / "users").glob("*/sessions"))
    return [saved_sessions_dir(), *accounts]


def config_dir() -> Path:
    """Return the user config directory, created if it doesn't exist.

    Raises :class:`NoHomeError` where this user may not make it, or a file is there.
    """
    path = config_path()
    if not is_dir(path):
        try:
            path.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            if file := next((p for p in (path, *path.parents) if p.is_file()), None):
                raise NoHomeError(
                    f"KT keeps its settings and sessions in {path}, but {file} is a "
                    "file and no folder. Name a folder with --home-dir, or in the "
                    "environment variable KT_CONFIG_DIR."
                ) from exc
            if exc.errno not in (errno.EACCES, errno.EPERM, errno.EROFS):
                raise
            raise NoHomeError(
                f"KT keeps its settings and sessions in {path}, and may not make that "
                "folder. Name another one in the environment variable KT_CONFIG_DIR."
            ) from exc
    return path


def config_subdir(*parts: str) -> Path:
    """Return ``config_dir() / parts`` with the path created."""
    path = config_dir().joinpath(*parts)
    path.mkdir(parents=True, exist_ok=True)
    return path


# Folders of KT's own that stand here for one at another computer.
_STAND_INS = ("hypha", "places")


def stands_for_place(path: str | Path) -> bool:
    """Whether ``path`` is a folder of KT's own that stands for one elsewhere.

    What lies above it is KT's and no part of a project: nobody looks for one there.
    """
    path, base = Path(path), config_path().joinpath(*_STAND_INS)
    return path.is_relative_to(base) or path.is_relative_to(resolved(base))


def is_folder(path: str) -> bool:
    """Whether ``path`` is a folder; one of KT's own that stands for a folder elsewhere
    is made again when it is gone."""
    if os.path.isdir(path):
        return True
    if not stands_for_place(path):
        return False
    Path(path).mkdir(parents=True, exist_ok=True)
    return True


__all__ = [
    "MIRRORED_SESSIONS",
    "OWN_SESSIONS",
    "START_LOCK",
    "config_dir",
    "config_subdir",
    "is_folder",
    "for_reader",
    "for_strangers",
    "own_home",
    "saved_sessions_dir",
    "saved_sessions_dirs",
    "server_run_dir",
    "speaks_from",
    "stands_for_place",
    "to_run",
    "with_home",
]
