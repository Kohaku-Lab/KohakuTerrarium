"""Paths from strings of a user (``file://`` URLs too), and where they really lead."""

import os
import re
import stat
from pathlib import Path
from urllib.parse import urlparse

from kohakuterrarium.utils.deferred import deferred

url2pathname = deferred("urllib.request:url2pathname")

_GIT_BASH = re.compile(r"/([A-Za-z])(?:/(.*))?$", re.DOTALL)
_JUNCTION = getattr(stat, "IO_REPARSE_TAG_MOUNT_POINT", 0)
_LONG = "\\\\?\\"
_LONG_SHARE = "\\\\?\\UNC\\"
_DELETED = "\\$Extend\\$Deleted\\"
_TRIES = 100


def real_path(path: str | Path) -> Path:
    """The absolute ``path`` with its links followed, to be compared with others.

    Right also for a file that is being replaced. Windows leaves its long-path prefix on
    what appears at that moment. A path into a network share that does not answer stays
    as written.
    """
    path = Path(path)
    try:
        text = str(_resolved(path))
    except OSError:
        text = os.path.abspath(path)
        if not text.startswith("\\\\"):
            raise
    if text.startswith(_LONG) and not str(path).startswith(_LONG):
        if text.startswith(_LONG_SHARE):
            return Path("\\\\" + text[len(_LONG_SHARE) :])
        return Path(text[len(_LONG) :])
    return Path(text)


def _resolved(path: Path) -> Path:
    """``path.resolve()``, asked anew while it gives the place of a file that somebody
    replaced in between: Windows keeps the old one among deleted files."""
    for _ in range(_TRIES):
        found = path.resolve()
        if _DELETED not in str(found):
            break
    return found


def named_entry(path: Path) -> Path:
    """The absolute entry that ``path`` names: a link itself, not where it leads."""
    if not path.name.strip(". "):
        return real_path(path)
    return real_path(path.parent) / path.name


def is_link(path: Path) -> bool:
    """Whether ``path`` is a symbolic link or a junction of Windows (blocking)."""
    try:
        found = os.lstat(path)
    except OSError:
        return False
    tag = getattr(found, "st_reparse_tag", 0)
    return stat.S_ISLNK(found.st_mode) or (tag != 0 and tag == _JUNCTION)


def coerce_fs_path(value: str | Path) -> Path:
    """Return a filesystem Path for a plain path or a local ``file://`` URL.

    Remote ``file://host/...`` strings raise ``ValueError`` on POSIX so
    callers cannot ``mkdir`` a folder named ``file:``. On Windows those
    URLs are UNC paths (``\\\\host\\share\\...``).
    """
    text = value if isinstance(value, str) else str(value)
    if not text:
        raise ValueError("path must be non-empty")
    if text.startswith("file:"):
        return _path_from_file_uri(text)
    return _on_its_drive(text) or Path(text).expanduser()


def file_reference_path(url: str) -> Path | None:
    """Return the path of a local file URL, excluding files of other computers."""
    if not isinstance(url, str) or not url.startswith("file://"):
        return None
    try:
        if urlparse(url).netloc.lower() not in ("", "localhost"):
            return None
        path = coerce_fs_path(url)
    except ValueError:
        return None
    return None if str(path).startswith(("\\\\", "//")) else path


def _on_its_drive(text: str) -> Path | None:
    """``C:/...`` for the ``/c/...`` that Git Bash prints on Windows, where one exists."""
    match = _GIT_BASH.match(text) if os.name == "nt" else None
    if match is None or os.path.lexists(text):
        return None
    drive = Path(f"{match[1]}:/")
    return drive / (match[2] or "") if drive.exists() else None


def env_fs_path_text(raw: str) -> str:
    """Keep a plain env path verbatim; parse only ``file:`` URIs.

    ``Path('/custom')`` on Windows becomes ``\\custom``, which breaks
    callers and tests that store POSIX env overrides as strings.
    """
    if raw.startswith("file:"):
        return str(coerce_fs_path(raw))
    return raw


def _path_from_file_uri(text: str) -> Path:
    rest = text[5:]
    if rest.startswith("\\"):
        return _from_windows_pathlib_form(rest)
    uri = text if text.startswith("file://") else "file://" + rest
    parsed = urlparse(uri)
    if parsed.scheme != "file":
        raise ValueError(f"unsupported file URI: {text!r}")
    if parsed.netloc and parsed.netloc.lower() != "localhost":
        if os.name != "nt":
            raise ValueError(f"unsupported file URI: {text!r}")
        share = url2pathname(parsed.path)
        return Path(f"\\\\{parsed.netloc}{share}")
    path = url2pathname(parsed.path)
    if not path:
        raise ValueError(f"unsupported file URI: {text!r}")
    if len(path) >= 3 and path[0] in "/\\" and path[1].isalpha() and path[2] == ":":
        path = path[1:]
    return Path(path)


def _from_windows_pathlib_form(rest: str) -> Path:
    """Recover ``file:\\C:\\Users\\...`` from ``str(Path(as_uri()))`` on Windows."""
    normalized = rest.replace("\\", "/")
    if len(rest) >= 3 and rest[1].isalpha() and rest[2] == ":":
        return _path_from_file_uri("file://" + normalized)
    return _path_from_file_uri("file://" + normalized.lstrip("/"))
