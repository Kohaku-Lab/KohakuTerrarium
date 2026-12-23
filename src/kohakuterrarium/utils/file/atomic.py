"""Replace a file as a whole, so that a reader or a crash never meets half of it."""

import ctypes
import json
import os
import stat
import tempfile
import time
from pathlib import Path
from typing import Any

PATIENCE = 10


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
            _replace(name, path)
    except BaseException:
        Path(name).unlink(missing_ok=True)
        raise


def _replace(source: str, target: Path) -> None:
    """Rename over ``target``; Windows refuses for a moment while somebody reads it."""
    for _ in range(PATIENCE):
        try:
            os.replace(source, target)
            return
        except PermissionError:
            time.sleep(0.02)
    os.replace(source, target)


def _replace_keeping_access(source: str, target: Path) -> None:
    if os.name == "nt":
        # ReplaceFileW gives the new file the access list of the old one.
        replaced = ctypes.windll.kernel32.ReplaceFileW(
            ctypes.c_wchar_p(str(target)), ctypes.c_wchar_p(source), None, 0, None, None
        )
        if replaced:
            return
    else:
        old, new = target.stat(), os.stat(source)
        if (old.st_uid, old.st_gid) != (new.st_uid, new.st_gid):
            try:
                os.chown(source, old.st_uid, old.st_gid)
            except PermissionError:
                pass
        os.chmod(source, stat.S_IMODE(old.st_mode))
    _replace(source, target)


def write_json(path: Path, value: Any) -> None:
    """Replace ``path`` with ``value`` as readable JSON (requires blocking)."""
    text = json.dumps(value, ensure_ascii=False, indent=2)
    write_atomic(path, text.encode("utf-8"))


def read_json(path: Path) -> Any:
    """The JSON of ``path``; ``None`` when it is missing or cannot be read."""
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


__all__ = ["read_json", "write_atomic", "write_json"]
