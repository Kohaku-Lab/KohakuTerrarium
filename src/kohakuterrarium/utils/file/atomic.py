"""Replace a file as a whole, so that no reader or crash meets half of it, and read one."""

import ctypes
import errno
import hashlib
import json
import os
import stat
import tempfile
import time
from collections.abc import Callable
from pathlib import Path
from typing import IO, Any, TypeVar

from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.timing.found_at import refused

rename_over_open = deferred("kohakuterrarium.utils.platform.over_open:rename_over_open")

logger = get_logger(__name__)

T = TypeVar("T")

# Stands in the name of a file whose content nobody could read, before its mark.
DAMAGED = ".damaged-"

# How long another program, an antivirus or one that syncs, may hold a file.
PATIENCE_SECONDS = 2.0
# One that opens it again and again leaves only short gaps.
_PAUSE_SECONDS = 0.02
# What Windows says while anybody has the target open, a scanner too.
_ACCESS_DENIED = 5
# A folder that takes no new file, or a file that is mounted by itself.
_ONLY_IN_PLACE = {errno.EACCES, errno.EPERM, errno.EBUSY}
# DACL_SECURITY_INFORMATION
_ACCESS_LIST = 4


def patiently(act: Callable[[], T]) -> T:
    """What ``act`` gives, tried anew for a moment while Windows refuses it because
    another program holds the file (requires blocking)."""
    until = time.monotonic() + PATIENCE_SECONDS
    while True:
        try:
            return act()
        except PermissionError as error:
            if os.name != "nt" or time.monotonic() >= until or _lasting(error):
                raise
        time.sleep(_PAUSE_SECONDS)


def _lasting(error: PermissionError) -> bool:
    """Whether no waiting changes ``error``: a folder that was opened as a file, or a
    file that is marked read-only."""
    opened = error.winerror is None
    for name in (error.filename, error.filename2):
        try:
            found = os.lstat(name) if name else None
        except (OSError, TypeError):
            continue
        if found and stat.S_ISDIR(found.st_mode):
            return opened
        if found and found.st_file_attributes & stat.FILE_ATTRIBUTE_READONLY:
            return not opened
    return False


def _replace(source: str | Path, target: str | Path) -> None:
    """``os.replace``, on Windows also over a file that somebody has open."""
    try:
        os.replace(source, target)
    except PermissionError as error:
        denied = os.name == "nt" and error.winerror == _ACCESS_DENIED
        if not denied or not rename_over_open(source, target):
            raise


def wait_until_free(path: str | Path) -> None:
    """Return once ``path`` can be written, or raise why not (requires blocking)."""
    if os.access(path, os.W_OK):
        patiently(lambda: open(path, "r+b").close())
    else:
        open(path, "r+b").close()


def write_atomic(path: Path, data: bytes, *, keep_access: bool = False) -> None:
    """Replace ``path`` with ``data`` (requires blocking).

    With ``keep_access`` the new file has the owner and the permissions of the
    old one; otherwise only the current user may read it on POSIX.
    """
    _write(path, data, path if keep_access else None)


def _write(path: Path, data: bytes, access_of: Path | None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, name = tempfile.mkstemp(
        dir=str(path.parent), prefix=path.name + ".", suffix=".kt-tmp"
    )
    try:
        with os.fdopen(handle, "wb") as file:
            file.write(data)
            file.flush()
            os.fsync(file.fileno())
        if access_of is not None and access_of.exists():
            _copy_access(access_of, name)
        replace_file(name, path)
    except BaseException:
        Path(name).unlink(missing_ok=True)
        raise


def write_user_file(path: Path, data: bytes) -> None:
    """Replace a file of the user's own work with ``data`` (requires blocking).

    It keeps its access; a new one gets that of any file the user makes. One that
    cannot be replaced, only written, is written in its place.
    """
    there = path.exists()
    new = os.name != "nt" and not there
    if new:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.touch()
    try:
        write_atomic(path, data, keep_access=True)
    except BaseException as error:
        if new:
            path.unlink(missing_ok=True)
        if not (there and getattr(error, "errno", None) in _ONLY_IN_PLACE):
            raise
        path.write_bytes(data)


def write_user_text(path: Path, text: str) -> None:
    """:func:`write_user_file` for a text, with the line ends that the file has."""
    crlf = path.is_file() and b"\r\n" in read_all(path)
    text = text.replace("\r\n", "\n")
    write_user_file(path, (text.replace("\n", "\r\n") if crlf else text).encode())


def replace_file(source: str | Path, target: str | Path) -> None:
    """Rename over ``target``, also when a program holds one of both for a moment.

    Requires blocking.
    """
    patiently(lambda: _replace(source, target))


def move_to(source: Path, target: Path) -> None:
    """Rename a file or folder to a name that is free; the rest as :func:`replace_file`."""
    patiently(lambda: source.rename(target))


def remove_file(path: Path) -> None:
    """Delete ``path`` if it is there, also when a program holds it for a moment.

    Requires blocking.
    """
    patiently(lambda: path.unlink(missing_ok=True))


def _copy_access_list(source: Path, target: str) -> None:
    """Give ``target`` who may use ``source`` on Windows, as far as it can be read."""
    security = ctypes.WinDLL("advapi32")
    size = ctypes.c_ulong()
    asked = (ctypes.c_wchar_p(str(source)), _ACCESS_LIST)
    security.GetFileSecurityW(*asked, None, 0, ctypes.byref(size))
    held = ctypes.create_string_buffer(size.value)
    if size.value and security.GetFileSecurityW(*asked, held, size, ctypes.byref(size)):
        security.SetFileSecurityW(ctypes.c_wchar_p(target), _ACCESS_LIST, held)


def _copy_access(source: Path, target: str) -> None:
    """Give ``target`` the owner and the permissions of ``source``."""
    if os.name == "nt":
        # ReplaceFileW keeps them too, but leaves a moment without any file.
        _copy_access_list(source, target)
    else:
        old, new = source.stat(), os.stat(target)
        if (old.st_uid, old.st_gid) != (new.st_uid, new.st_gid):
            try:
                os.chown(target, old.st_uid, old.st_gid)
            except PermissionError:
                pass
        os.chmod(target, stat.S_IMODE(old.st_mode))


def open_to_read(
    path: str | Path,
    *,
    encoding: str | None = None,
    errors: str | None = None,
    newline: str | None = None,
) -> IO[Any]:
    """Open ``path`` for its bytes, or its text in ``encoding`` (requires blocking).

    Windows refuses for a moment after the file was renamed to ``path``. One that stays
    refused is told with :func:`refused`.
    """
    path, mode = Path(path), "r" if encoding else "rb"
    how = {"encoding": encoding, "errors": errors, "newline": newline}
    return _unless_refused(path, lambda: path.open(mode, **how))


def read_all(path: str | Path, *, encoding: str | None = None) -> Any:
    """The bytes of ``path``, or its text in ``encoding``, as :func:`open_to_read` opens
    it; also a file whose bytes another program has locked is waited for."""

    path = Path(path)

    def read() -> Any:
        with path.open("r" if encoding else "rb", encoding=encoding) as file:
            return file.read()

    return _unless_refused(path, read)


def _unless_refused(path: Path, act: Callable[[], T]) -> T:
    try:
        return patiently(act)
    except FileNotFoundError:
        raise
    except OSError:
        refused(path)
        raise


def write_json(path: Path, value: Any) -> None:
    """Replace ``path`` with ``value`` as readable JSON (requires blocking)."""
    text = json.dumps(value, ensure_ascii=False, indent=2)
    write_atomic(path, text.encode("utf-8"))


def read_json(path: Path) -> Any:
    """The JSON of ``path``; ``None`` when it is missing or cannot be read."""
    try:
        return json.loads(read_all(path, encoding="utf-8"))
    except (OSError, ValueError):
        return None


def read_json_to_change(path: Path) -> Any:
    """The JSON of ``path`` for who writes it back; ``None`` when it is missing or broken.

    What a broken one holds is kept beside it. Raises ``OSError`` when it cannot be
    read, so that it is not written over then.
    """
    try:
        data = read_all(path)
    except FileNotFoundError:
        return None
    try:
        return json.loads(data.decode("utf-8"))
    except ValueError:
        keep_damaged(path, data)
        return None


def keep_damaged(path: Path, data: bytes) -> None:
    """Keep ``data``, the content of ``path`` that nobody can read, in a file beside it.

    The file is for the same people as ``path``. The same content is kept once.
    """
    mark = hashlib.sha256(data).hexdigest()[:8]
    kept = path.with_name(f"{path.name}{DAMAGED}{mark}")
    if not data.strip() or kept.exists():
        return
    try:
        _write(kept, data, path)
    except OSError as error:
        logger.warning("A damaged file is not kept", path=str(path), error=str(error))
    else:
        logger.warning("A damaged file is kept", path=str(path), kept=str(kept))


__all__ = [
    "DAMAGED",
    "keep_damaged",
    "move_to",
    "open_to_read",
    "patiently",
    "read_all",
    "read_json",
    "read_json_to_change",
    "remove_file",
    "replace_file",
    "wait_until_free",
    "write_atomic",
    "write_json",
    "write_user_file",
]
