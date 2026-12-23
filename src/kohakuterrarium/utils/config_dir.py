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

import os
from pathlib import Path

from kohakuterrarium.utils.file.look import is_dir
from kohakuterrarium.utils.file.path import coerce_fs_path

_DEFAULT = "~/.kohakuterrarium"


def config_path() -> Path:
    """Return where the user config directory is, without creating it.

    Honors the ``KT_CONFIG_DIR`` environment variable; falls back to
    ``~/.kohakuterrarium``.  Always returns an absolute :class:`Path`.
    """
    raw = os.environ.get("KT_CONFIG_DIR") or _DEFAULT
    path = coerce_fs_path(raw)
    if not path.is_absolute():
        # A relative override would otherwise be created under whatever the
        # working directory happens to be, and move with it.
        path = Path(os.path.abspath(path))
    return path


def server_run_dir() -> Path:
    """Return where the background server keeps ``web.pid``, ``web.json`` and ``web.log``.

    ``KT_SERVER_RUN_DIR`` names it for a server whose config directory differs
    from the one of the command that started it. The directory is not created.
    """
    explicit = os.environ.get("KT_SERVER_RUN_DIR")
    return coerce_fs_path(explicit) if explicit else config_path() / "run"


def saved_sessions_dir() -> Path:
    """Return where sessions are saved; ``KT_SESSION_DIR`` names another place."""
    explicit = os.environ.get("KT_SESSION_DIR")
    return coerce_fs_path(explicit) if explicit else config_dir() / "sessions"


def config_dir() -> Path:
    """Return the user config directory, created if it doesn't exist."""
    path = config_path()
    if not is_dir(path):
        path.mkdir(parents=True, exist_ok=True)
    return path


def config_subdir(*parts: str) -> Path:
    """Return ``config_dir() / parts`` with the path created."""
    path = config_dir().joinpath(*parts)
    path.mkdir(parents=True, exist_ok=True)
    return path


__all__ = ["config_dir", "config_subdir", "saved_sessions_dir", "server_run_dir"]
