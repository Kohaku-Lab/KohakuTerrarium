"""What it means when this computer refuses a file: a full disk, no access, no drive."""

import errno
import os
import re
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from kohakuterrarium.errors import ComputerRefusedError, KTError
from kohakuterrarium.utils.file.share import can_lock, on_share
from kohakuterrarium.utils.platform.disk_room import is_full

FULL = "no_space"
DENIED = "denied"
HELD = "held"
READ_ONLY = "read_only"
NO_DRIVE = "no_drive"
BROKEN = "broken"
GONE = "gone"
NO_LOCKS = "no_locks"
IN_CLOUD = "in_cloud"
TOO_LONG = "too_long"
BAD_NAME = "bad_name"
UNSEEN = "unseen"
DEVICE = "device"

_SENTENCES = {
    FULL: "The disk is full, so {path} could not be written. Free some space.",
    DENIED: (
        "This computer does not let KT use {path}. It may be read-only, belong to "
        "another account, or be held by another program such as an antivirus or OneDrive."
    ),
    HELD: (
        "Another program is using {path}, such as an antivirus or OneDrive. "
        "It can be used once that program lets go of it."
    ),
    READ_ONLY: "{path} is on a disk that can only be read.",
    NO_DRIVE: "{path} cannot be reached, because {drive} is not there.",
    BROKEN: "The disk of {path} gave an error. Look whether it is still in order.",
    GONE: (
        "{path} is not there. It was moved or deleted, or the drive it is on is not "
        "connected."
    ),
    NO_LOCKS: (
        "The network share of {path} cannot lock files, so the databases of KT do not "
        "work there. Choose another folder: KT_CONFIG_DIR or --home-dir for all of KT, "
        "KT_SESSION_DIR for the sessions. Or have the share mounted with the option "
        "nobrl (SMB)."
    ),
    IN_CLOUD: (
        "{path} is only in the cloud and could not be fetched. Look whether OneDrive, "
        "or the program that syncs this folder, is running and online."
    ),
    TOO_LONG: "The name of {path} is too long for this disk. Choose a shorter one.",
    BAD_NAME: (
        "Windows does not take the name of {path}. Leave out these characters: "
        '< > : " | ? *'
    ),
    UNSEEN: (
        "The name of {path} has a line break or another invisible character, which "
        "Windows does not take. Leave it out."
    ),
    DEVICE: (
        "Windows keeps the name of {path} for a device, so no file can be called that. "
        "Choose another name."
    ),
}
_NOTHING_SAVED = "The disk is full, so nothing can be saved. Free some space."
_DRIVE_ALONE = "{drive} is not there. Connect that drive, or choose another folder."
_CODES = {
    errno.ENOSPC: FULL,
    errno.EDQUOT: FULL,
    errno.EACCES: DENIED,
    errno.EPERM: DENIED,
    errno.EROFS: READ_ONLY,
    errno.EIO: BROKEN,
    errno.ENAMETOOLONG: TOO_LONG,
}
# Sharing and lock violations, a write-protected disk, a full one, a drive not ready.
_WINDOWS_CODES = {
    19: READ_ONLY,
    21: NO_DRIVE,
    32: HELD,
    33: HELD,
    39: FULL,
    112: FULL,
    1117: BROKEN,
    **dict.fromkeys((*range(358, 399), 404, 426), IN_CLOUD),
}
# A name that is too long or has a character Windows does not take, and what Python
# makes of these and of a file that the cloud does not give.
_NAME_CODES = {123, 206}
# FILE_ATTRIBUTE_OFFLINE, _RECALL_ON_OPEN and _RECALL_ON_DATA_ACCESS
_ELSEWHERE = 0x1000 | 0x40000 | 0x400000
_NAME_MOST = 255
_NEVER_IN_NAMES = set('<>:"|?*')
# What SQLite says, which names no file.
_DATABASE = {
    "database or disk is full": FULL,
    "attempt to write a readonly database": DENIED,
    "database is locked": HELD,
    "unable to open database file": DENIED,
    "disk i/o error": BROKEN,
    "locking protocol": BROKEN,
}
_LOCKED_SAID = re.compile(r"database is locked|locking protocol", re.IGNORECASE)
# A full disk in the text of an error that crossed a process; the first is ``_SENTENCES``.
_FULL_SAID = re.compile(
    r"the disk is full, so |database or disk is full|"
    r"\[(?:errno 28|winerror (?:39|112))\]",
    re.IGNORECASE,
)
# The file that is written first, or the lock beside it, tells people nothing.
_BESIDE = re.compile(r"(?:\.[^.]+\.kt-tmp|\.lock)$")


def computer_refusal(
    error: BaseException, path: str | Path = ""
) -> ComputerRefusedError | None:
    """Why this computer refused the file that ``error`` is about; None for other errors.

    ``path`` is that file where the error does not name it.
    """
    if isinstance(error, ComputerRefusedError):
        return error
    if isinstance(error, KTError):
        return None
    said = str(error).lower()
    code = next((code for text, code in _DATABASE.items() if text in said), "")
    if code == BROKEN and path and is_full(Path(path).parent):
        code = FULL
    if isinstance(error, OSError):
        path = path or error.filename2 or error.filename or ""
        code = code or _code_of(error, path)
    elif code not in ("", FULL) and path and not os.path.exists(path):
        return file_gone(path)
    if not code or not path:
        return None
    if code in (HELD, BROKEN) and not isinstance(error, OSError):
        return without_locks(error, Path(path).parent) or _refused(code, path)
    return _refused(code, path)


def without_locks(error: BaseException, folder: Path) -> ComputerRefusedError | None:
    """The refusal when a database in ``folder`` failed because its share locks nothing."""
    if isinstance(error, ComputerRefusedError):
        return error if error.code == NO_LOCKS else None
    if not _LOCKED_SAID.search(str(error)):
        return None
    return cannot_lock(folder)


def cannot_lock(folder: Path) -> ComputerRefusedError | None:
    """What to say of ``folder`` when it is on a share that cannot lock files."""
    if on_share(folder) and not can_lock(folder):
        return _refused(NO_LOCKS, folder)
    return None


def unreadable_for_room(error: BaseException, folder: Path) -> bool:
    """Whether a database in ``folder`` could not be opened because its disk is full."""
    said = str(error).lower()
    full = disk_full(error) is not None or "disk i/o error" in said
    return full and is_full(folder)


@contextmanager
def opening_database(path: str | Path) -> Iterator[None]:
    """Say of a database at ``path`` that fails in here when that is because its disk is
    full or its share cannot lock files.
    """
    folder = Path(path).parent
    try:
        yield
    except Exception as error:
        if unreadable_for_room(error, folder):
            raise ComputerRefusedError(FULL, _NOTHING_SAVED) from error
        if (refusal := without_locks(error, folder)) is None:
            raise
        raise refusal from error


def disk_full(error: BaseException | None) -> ComputerRefusedError | None:
    """The refusal of a full disk when ``error``, or what it came from, tells of one."""
    seen: set[int] = set()
    while error is not None and id(error) not in seen:
        if _FULL_SAID.search(str(error)):
            return ComputerRefusedError(FULL, _NOTHING_SAVED)
        seen.add(id(error))
        error = error.__cause__ or error.__context__
    return None


def is_cut_off(error: BaseException, path: str | Path) -> bool:
    """Whether ``error`` says that an open database no longer reaches its file ``path``."""
    refusal = computer_refusal(error, path)
    return refusal is not None and refusal.code in (BROKEN, GONE, NO_DRIVE)


def file_gone(path: str | Path) -> ComputerRefusedError:
    """What to raise when a file that was in use is not there any more."""
    anchor = Path(path).anchor
    away = bool(anchor) and not os.path.exists(anchor)
    return _refused(NO_DRIVE if away else GONE, path)


def make_folder_in(folder: Path, root: Path) -> None:
    """Make ``folder`` below ``root``, which is in use; raises while ``root`` is away.

    A folder made in the place of one that went away keeps that from coming back.
    """
    if not root.is_dir():
        raise file_gone(root)
    folder.mkdir(parents=True, exist_ok=True)


def _refused(code: str, path: str | Path) -> ComputerRefusedError:
    file = _BESIDE.sub("", os.fsdecode(path) if isinstance(path, bytes) else str(path))
    file = "".join(one if ord(one) >= 32 else repr(one)[1:-1] for one in file)
    drive = Path(file).anchor
    alone = code == NO_DRIVE and Path(file) == Path(drive)
    text = (_DRIVE_ALONE if alone else _SENTENCES[code]).format(path=file, drive=drive)
    return ComputerRefusedError(code, text)


def _code_of(error: OSError, path: str | Path) -> str:
    if isinstance(error, FileNotFoundError):
        if os.name == "nt" and any(
            set(part) & _NEVER_IN_NAMES for part in _names(path)
        ):
            return BAD_NAME
        anchor = Path(os.fsdecode(path)).anchor
        return NO_DRIVE if anchor and not os.path.exists(anchor) else ""
    number = getattr(error, "winerror", None) or 0
    if code := _WINDOWS_CODES.get(number) or _CODES.get(error.errno or 0):
        return code
    unnamed = os.name == "nt" and error.errno == errno.EINVAL and not number
    return _code_of_name(path) if unnamed or number in _NAME_CODES else ""


def _code_of_name(path: str | Path) -> str:
    """Windows: why it takes ``path`` for no argument at all; "" when nothing shows."""
    try:
        if os.lstat(path).st_file_attributes & _ELSEWHERE:
            return IN_CLOUD
    except (OSError, ValueError):
        pass
    parts = _names(path)
    if any(len(part.encode("utf-16-le", "replace")) > 2 * _NAME_MOST for part in parts):
        return TOO_LONG
    if any(ord(letter) < 32 for part in parts for letter in part):
        return UNSEEN
    return BAD_NAME if any(set(part) & _NEVER_IN_NAMES for part in parts) else ""


def _names(path: str | Path) -> tuple[str, ...]:
    """The names in ``path``; ``a:`` is one where no root follows it."""
    path = Path(os.fsdecode(path))
    return path.parts[1:] if path.root else path.parts


def device_name(path: str | Path, place: Path) -> ComputerRefusedError | None:
    """The refusal when Windows opens a device, such as NUL, at ``place``.

    ``path`` is how it was asked for.
    """
    if os.name != "nt":
        return None
    # The older a Windows, the more names it takes for devices, and it says so itself.
    is_device = os.path.abspath(place).startswith("\\\\.\\")
    return _refused(DEVICE, path) if is_device or place.name.upper() == "NUL" else None


def kept_name(place: Path) -> Path:
    """``place`` as Windows keeps it: without a dot or a space at the end of a name."""
    if os.name != "nt":
        return place
    names = [name.rstrip(". ") or name for name in place.parts[1:]]
    return Path(place.anchor, *names)


def why_unreadable(path: Path, error: Exception) -> str:
    """Why the settings file ``path`` cannot be read."""
    refusal = computer_refusal(error, path) if isinstance(error, OSError) else None
    return str(
        refusal or f"Cannot read {path.name}. Check the YAML and file permissions."
    )


__all__ = [
    "BAD_NAME",
    "DENIED",
    "DEVICE",
    "FULL",
    "GONE",
    "HELD",
    "NO_DRIVE",
    "READ_ONLY",
    "TOO_LONG",
    "UNSEEN",
    "cannot_lock",
    "computer_refusal",
    "device_name",
    "disk_full",
    "file_gone",
    "is_cut_off",
    "kept_name",
    "make_folder_in",
    "opening_database",
    "unreadable_for_room",
    "why_unreadable",
    "without_locks",
]
