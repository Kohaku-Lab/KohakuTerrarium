"""Replace a file as a whole, so that no reader or crash meets half of it, and read one."""

import ctypes
import json
import os
import stat
import tempfile
import time
from pathlib import Path
from typing import IO, Any

PATIENCE = 10
# DACL_SECURITY_INFORMATION
_ACCESS_LIST = 4


def write_atomic(path: Path, data: bytes, *, keep_access: bool = False) -> None:
    """Replace ``path`` with ``data`` (requires blocking).

    With ``keep_access`` the new file has the owner and the permissions of the
    old one; otherwise only the current user may read it on POSIX.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, name = tempfile.mkstemp(
        dir=str(path.parent), prefix=path.name + ".", suffix=".kt-tmp"
    )
    try:
        with os.fdopen(handle, "wb") as file:
            file.write(data)
            file.flush()
            os.fsync(file.fileno())
        if keep_access and path.exists():
            _replace_keeping_access(name, path)
        else:
            replace_file(name, path)
    except BaseException:
        Path(name).unlink(missing_ok=True)
        raise


def write_user_file(path: Path, data: bytes) -> None:
    """Replace a file of the user's own work with ``data`` (requires blocking).

    It keeps its access; a new one gets that of any file the user makes.
    """
    new = not path.exists()
    if new:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.touch()
    try:
        write_atomic(path, data, keep_access=True)
    except BaseException:
        if new:
            path.unlink(missing_ok=True)
        raise


def replace_file(source: str | Path, target: Path) -> None:
    """Rename over ``target``; Windows refuses for a moment while somebody reads it.

    Requires blocking.
    """
    for _ in range(PATIENCE):
        try:
            os.replace(source, target)
            return
        except PermissionError:
            time.sleep(0.02)
    os.replace(source, target)


def remove_file(path: Path) -> None:
    """Delete ``path`` if it is there; Windows refuses for a moment after the program
    that wrote it was ended.

    Requires blocking.
    """
    for _ in range(PATIENCE):
        try:
            path.unlink(missing_ok=True)
            return
        except PermissionError:
            time.sleep(0.02)
    path.unlink(missing_ok=True)


def _copy_access_list(source: Path, target: str) -> None:
    """Give ``target`` who may use ``source`` on Windows, as far as it can be read."""
    security = ctypes.WinDLL("advapi32")
    size = ctypes.c_ulong()
    asked = (ctypes.c_wchar_p(str(source)), _ACCESS_LIST)
    security.GetFileSecurityW(*asked, None, 0, ctypes.byref(size))
    held = ctypes.create_string_buffer(size.value)
    if size.value and security.GetFileSecurityW(*asked, held, size, ctypes.byref(size)):
        security.SetFileSecurityW(ctypes.c_wchar_p(target), _ACCESS_LIST, held)


def _replace_keeping_access(source: str, target: Path) -> None:
    if os.name == "nt":
        # ReplaceFileW would do both, but leaves a moment without any file.
        _copy_access_list(target, source)
    else:
        old, new = target.stat(), os.stat(source)
        if (old.st_uid, old.st_gid) != (new.st_uid, new.st_gid):
            try:
                os.chown(source, old.st_uid, old.st_gid)
            except PermissionError:
                pass
        os.chmod(source, stat.S_IMODE(old.st_mode))
    replace_file(source, target)


def open_to_read(path: Path, *, encoding: str | None = None) -> IO[Any]:
    """Open ``path`` for its bytes, or its text in ``encoding`` (requires blocking).

    Windows refuses for a moment after the file was renamed to ``path``.
    """
    mode = "r" if encoding else "rb"
    left = PATIENCE if os.name == "nt" else 0
    while True:
        try:
            return path.open(mode, encoding=encoding)
        except PermissionError:
            if not left:
                raise
        left -= 1
        time.sleep(0.02)


def write_json(path: Path, value: Any) -> None:
    """Replace ``path`` with ``value`` as readable JSON (requires blocking)."""
    text = json.dumps(value, ensure_ascii=False, indent=2)
    write_atomic(path, text.encode("utf-8"))


def read_json(path: Path) -> Any:
    """The JSON of ``path``; ``None`` when it is missing or cannot be read."""
    try:
        with open_to_read(path, encoding="utf-8") as file:
            return json.load(file)
    except (OSError, ValueError):
        return None


def read_json_to_change(path: Path) -> Any:
    """The JSON of ``path`` for who writes it back; ``None`` when it is missing or broken.

    Raises ``OSError`` when it cannot be opened, so that it is not written over then.
    """
    try:
        with open_to_read(path, encoding="utf-8") as file:
            return json.load(file)
    except (FileNotFoundError, ValueError):
        return None


__all__ = [
    "open_to_read",
    "read_json",
    "read_json_to_change",
    "remove_file",
    "replace_file",
    "write_atomic",
    "write_json",
    "write_user_file",
]
