"""Folders on a network share, where a database needs another way to be kept.

The write-ahead log of SQLite needs memory that all its users share, so there it waits
for half a minute at a time or fails.
"""

import ctypes
import hashlib
import os
import re
import sqlite3
import subprocess
import sys
import tempfile
from functools import lru_cache
from pathlib import Path

from kohakuterrarium.utils.file.path import coerce_fs_path

SHARE = "share"
_KINDS = re.compile(
    r"nfs\d?|cifs|smb\w*|afs\w*|afpfs|ncpfs|lustre|gpfs|beegfs|ceph|webdav"
    r"|fuse\.(?:sshfs|davfs\w*|glusterfs|ceph\w*|rclone|gvfsd-fuse)"
)
_REMOTE_DRIVE = 4  # DRIVE_REMOTE of GetDriveTypeW
_LOCK_WAIT_S = 1.0


def on_share(path: str | Path) -> bool:
    """Whether ``path``, which need not be there yet, is on a network share."""
    kind = file_system(coerce_fs_path(path))
    return kind == SHARE or _KINDS.fullmatch(kind) is not None


def beside_program(path: str | Path) -> bool:
    """Whether ``path``, which need not be there yet, is on the drive of this program.

    When that drive goes away the program ends in any case.
    """
    path = coerce_fs_path(path)
    device = _device(Path(os.path.abspath(path)))
    return device is not None and device == _own_device() and not on_share(path)


@lru_cache(maxsize=1)
def _own_device() -> int | None:
    return _device(Path(os.path.abspath(os.__file__)))


def _device(path: Path) -> int | None:
    """The device of ``path``, or of the nearest folder above it that is there."""
    for place in (path, *path.parents):
        try:
            return os.stat(place).st_dev
        except OSError:
            continue
    return None


def file_system(path: Path) -> str:
    """The kind of file system of ``path`` as the system names it, or ``""``."""
    path = Path(os.path.abspath(path))
    if sys.platform == "win32":
        return _of_drive(path.anchor)
    if (device := _device(path)) is None:
        return ""
    if sys.platform != "darwin":
        return _of_device(device)
    while not path.is_mount():
        path = path.parent
    return _of_mac_mount(device, str(path))


def _of_drive(anchor: str) -> str:
    if anchor.startswith("\\\\") and anchor[2:4] not in ("?\\", ".\\"):
        return SHARE
    kind = ctypes.windll.kernel32.GetDriveTypeW(ctypes.c_wchar_p(anchor))
    return SHARE if kind == _REMOTE_DRIVE else ""


@lru_cache(maxsize=64)
def _of_device(device: int) -> str:
    number = f"{os.major(device)}:{os.minor(device)}"
    try:
        mounts = Path("/proc/self/mountinfo").read_text("utf-8", errors="replace")
    except OSError:
        return ""
    for line in mounts.splitlines():
        before, _, after = line.partition(" - ")
        if before.split(" ")[2:3] == [number]:
            return after.partition(" ")[0]
    return ""


@lru_cache(maxsize=64)
def _of_mac_mount(device: int, mount: str) -> str:
    """The kind of what is mounted at ``mount``; ``device`` tells one from the next."""
    try:
        said = subprocess.run(["/sbin/mount"], capture_output=True, text=True).stdout
    except OSError:
        return ""
    found = re.search(rf" on {re.escape(mount)} \((\w+)", said)
    return found[1] if found else ""


def journal_mode(path: str | Path) -> str:
    """The ``journal_mode`` of SQLite for a database at ``path``."""
    return "DELETE" if on_share(path) else "WAL"


def can_lock(folder: str | Path) -> bool:
    """Whether SQLite can keep a database in ``folder``; blocks for a second at most."""
    try:
        return _locks(str(folder))
    except (OSError, sqlite3.Error):
        # Something else is wrong with it, which whoever uses it is told.
        return True


@lru_cache(maxsize=64)
def _locks(folder: str) -> bool:
    with tempfile.TemporaryDirectory(prefix=".kt-lock-", dir=folder) as probe:
        db = sqlite3.connect(Path(probe) / "probe.db", timeout=_LOCK_WAIT_S)
        try:
            db.execute("CREATE TABLE probe(x)")
            db.commit()
        except sqlite3.OperationalError as error:
            if "locked" in str(error) or "locking" in str(error):
                return False
            raise
        finally:
            db.close()
    return True


def on_this_computer(folder: Path) -> Path:
    """Where what can be made anew from the files in ``folder`` is kept.

    That is ``folder`` itself, or for one on a share a folder of this computer.
    """
    if not on_share(folder):
        return folder
    name = hashlib.sha256(os.path.normcase(folder).encode()).hexdigest()[:16]
    place = _cache() / name
    place.mkdir(parents=True, exist_ok=True, mode=0o700)
    return place


def _cache() -> Path:
    """The user's own folder for such things, or one for temporary files."""
    if os.name == "nt":
        usual = os.environ.get("LOCALAPPDATA") or tempfile.gettempdir()
    else:
        usual = os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache"
    if not on_share(usual):
        return Path(usual) / "kohakuterrarium"
    if os.name == "nt":
        return Path(tempfile.gettempdir()) / "kohakuterrarium"
    lasting = "/var/tmp" if os.access("/var/tmp", os.W_OK) else tempfile.gettempdir()
    place = Path(lasting) / f"kohakuterrarium-{os.getuid()}"
    place.mkdir(mode=0o700, exist_ok=True)
    if place.is_symlink() or place.stat().st_uid != os.getuid():
        return _of_this_run()
    return place


@lru_cache(maxsize=1)
def _of_this_run() -> Path:
    """For when somebody else has made the folder; what is kept there is private."""
    return Path(tempfile.mkdtemp(prefix="kohakuterrarium-"))


__all__ = [
    "beside_program",
    "can_lock",
    "file_system",
    "journal_mode",
    "on_share",
    "on_this_computer",
]
