"""
File safety guards for tool operations.

Provides three independent guards used by file-manipulating tools:

1. **Read state tracking**: Records which files the model has read,
   enforces read-before-write, detects a file that changed since.
2. **Path boundary check**: Notes or blocks access to files outside
   the agent's working directory. A noted path is used normally; the
   tool result says once that it lies outside.
3. **Binary file detection**: Prevents reading/editing binary files
   that would produce garbled output.
"""

import hashlib
import os
from collections.abc import Callable, Iterable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

from kohakuterrarium.utils.file.look import resolved
from kohakuterrarium.utils.file.path import real_path
from kohakuterrarium.utils.file.scope import Access, Refusal
from kohakuterrarium.utils.file.text.encoding import utf16_of
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


# -- File Read State -------------------------------------------------------

# Up to this size a file that was read is known again by what it holds.
_MOST_HASHED = 2 * 1024 * 1024
# How many of the files read last are kept.
MAX_KEPT_READS = 500


@dataclass(slots=True)
class FileReadRecord:
    """Record of a file read by the agent."""

    path: str  # resolved absolute path
    mtime_ns: int  # os.stat st_mtime_ns at read time
    partial: bool  # True if offset/limit was used
    timestamp: float  # wall-clock time of read (time.time())
    digest: str = ""  # of its bytes, "" for a large file


class FileReadState:
    """Tracks which files the agent has read and when.

    Used by tools that replace a file to enforce read-before-write and
    detect staleness (file modified since last read). ``on_read`` is called
    after each read that was recorded.
    """

    def __init__(self) -> None:
        self._records: dict[str, FileReadRecord] = {}
        self.on_read: Callable[[], None] | None = None

    def record_read(
        self,
        path: str,
        mtime_ns: int,
        partial: bool,
        timestamp: float,
    ) -> None:
        """Record that a file was read."""
        resolved = str(Path(path).resolve())
        self._records.pop(resolved, None)
        self._records[resolved] = FileReadRecord(
            path=resolved,
            mtime_ns=mtime_ns,
            partial=partial,
            timestamp=timestamp,
            digest=_digest(resolved, mtime_ns),
        )
        if self.on_read is not None:
            self.on_read()

    def get(self, path: str) -> FileReadRecord | None:
        """Get the read record for a path, or None if never read."""
        resolved = str(Path(path).resolve())
        return self._records.get(resolved)

    def clear(self) -> None:
        """Clear all read records."""
        self._records.clear()

    def rows(self, folder: str | Path) -> list[list[Any]]:
        """The files read last as plain data; those in ``folder`` by their place in it."""
        if not self._records:
            return []
        base = Path(folder).resolve()
        return [
            [_place(one.path, base), one.mtime_ns, one.partial, one.timestamp]
            + [one.digest]
            for one in list(self._records.values())[-MAX_KEPT_READS:]
        ]

    def load(self, rows: Any, folder: str | Path) -> None:
        """Take in what :meth:`rows` gave, for ``folder``, as older than all read since."""
        newer, self._records = self._records, {}
        for row in rows if isinstance(rows, list) else ():
            try:
                place, mtime_ns, partial, timestamp, digest = row
                path = str((Path(folder) / place).resolve())
                self._records[path] = FileReadRecord(
                    path, int(mtime_ns), bool(partial), float(timestamp), str(digest)
                )
            except (TypeError, ValueError, OSError):
                continue
        for path, record in newer.items():
            self._records.pop(path, None)
            self._records[path] = record


def _place(path: str, base: Path) -> str:
    inside = Path(path)
    return inside.relative_to(base).as_posix() if inside.is_relative_to(base) else path


def _digest(path: str, mtime_ns: int | None = None) -> str:
    """A hash of the file, or "" when it is large or not the one of ``mtime_ns``."""
    try:
        if os.stat(path).st_size > _MOST_HASHED:
            return ""
        found = hashlib.blake2b(Path(path).read_bytes(), digest_size=16).hexdigest()
        if mtime_ns is not None and os.stat(path).st_mtime_ns != mtime_ns:
            return ""
    except OSError:
        return ""
    return found


def file_mark(path: str | Path) -> tuple[int, int | str]:
    """What tells a file from what it is after a change; of a missing one as well."""
    try:
        found = os.stat(path)
    except OSError:
        return -1, 0
    return found.st_size, _digest(str(path)) or found.st_mtime_ns


def check_read_before_write(
    file_read_state: FileReadState | None,
    path: str,
) -> str | None:
    """Check if a file was read before attempting to write over it.

    Returns an error message string if the guard fails, or None if OK.
    This is a HARD guard: the tool should return this as an error.

    Rules:
    - New file (does not exist on disk): always allowed
    - Existing file, never read: blocked
    - Existing file, read, and another one since: blocked (stale)
    - Existing file, read, and still as it was: allowed
    """
    resolved = Path(path).resolve()

    if not resolved.exists():
        return None  # new file, OK

    if file_read_state is None:
        return (
            f"Cannot write to '{path}': file has not been read yet. "
            "Use the read tool first to see the current contents."
        )

    record = file_read_state.get(str(resolved))
    if record is None:
        return (
            f"Cannot write to '{path}': file has not been read yet. "
            "Use the read tool first to see the current contents."
        )

    try:
        current_mtime_ns = os.stat(resolved).st_mtime_ns
    except OSError:
        return None  # can't stat, let the write attempt handle it

    # Two writes shortly after each other can leave the same time.
    if record.digest:
        changed = _digest(str(resolved)) != record.digest
    else:
        changed = current_mtime_ns != record.mtime_ns
    if changed:
        return (
            f"Cannot write to '{path}': file was modified since last read. "
            "Read it again to see the current contents before writing."
        )

    return None  # all good


# -- Path Boundary Guard ---------------------------------------------------

PWD_GUARD_MODES = ("warn", "block", "off")
_notes: ContextVar[list[str] | None] = ContextVar("outside_path_notes", default=None)


@contextmanager
def noting_outside_paths() -> Iterator[list[str]]:
    """Collect what the guard notes about the paths one tool call uses."""
    notes: list[str] = []
    token = _notes.set(notes)
    try:
        yield notes
    finally:
        _notes.reset(token)


def note_outside(note: str) -> None:
    """Add what the guard of another computer noted about the paths of this call."""
    notes = _notes.get()
    if notes is not None:
        notes.append(note)


class OpenPaths(Protocol):
    """Tells which paths are closed to a creature whatever its config says."""

    def refusal(self, path: str | Path, access: Access = "read") -> Refusal: ...


class PathBoundaryGuard:
    """Notes or blocks file access outside the working directory.

    Modes:
    - "warn": allowed; the first use of a path is noted for the tool result
      (see :func:`noting_outside_paths`)
    - "block": always blocked
    - "off": no checks

    ``limits`` closes paths in every mode.
    """

    def __init__(
        self, cwd: str | Path, mode: str = "warn", *, limits: OpenPaths | None = None
    ) -> None:
        self.cwd = str(resolved(cwd))
        self.mode = mode
        self._limits = limits
        self._noted_paths: set[str] = set()
        # Exact files materialized from user-supplied inline attachments.
        # The owning controller revokes them when its live session ends.
        self._session_allowed_paths: set[str] = set()

    def allow_session_path(self, path: str | Path) -> bool:
        """Allow one exact attachment path for this session; whether it was not before."""
        known = len(self._session_allowed_paths)
        self._session_allowed_paths.add(str(Path(path).resolve()))
        return len(self._session_allowed_paths) > known

    def revoke_session_path(self, path: str | Path) -> None:
        """Remove a previously registered session attachment path."""
        self._session_allowed_paths.discard(str(Path(path).resolve()))

    @property
    def session_allowed_paths(self) -> frozenset[str]:
        """Return the exact live-session paths carried across cwd switches."""
        return frozenset(self._session_allowed_paths)

    def finds(self, paths: Iterable[Path]) -> Iterator[Path]:
        """The ``paths`` of a search that its results may show."""
        folders: dict[Path, bool] = {}
        for path in paths:
            if self._limits is not None:
                folder = path.parent
                if folder not in folders:
                    folders[folder] = not self._limits.refusal(folder)
                if not folders[folder] or (
                    path.is_symlink() and self._limits.refusal(path)
                ):
                    continue
            yield path

    def check(self, path: str, access: Access = "read") -> str | None:
        """Return why ``path`` is blocked, or None when the call may use it."""
        if self.mode == "off" and self._limits is None:
            return None

        resolved = real_path(path)
        cwd = Path(self.cwd)

        if str(resolved) in self._session_allowed_paths:
            return None

        if self._limits is not None and self._limits.refusal(resolved, access):
            return (
                f"Access denied: '{path}' is outside the folders you may use "
                f"(working directory: {self.cwd}). This operation is not allowed."
            )
        if self.mode == "off":
            return None

        # Check if path is under cwd. Use relative_to rather than
        # ``str.startswith(self.cwd + os.sep)``: at a filesystem root
        # ("E:\\" or "/") the naive prefix becomes "E:\\\\" / "//" and
        # every child path is misjudged as outside the workspace.
        # relative_to is also case-insensitive on Windows.
        try:
            resolved.relative_to(cwd)
        except ValueError:
            pass  # outside cwd
        else:
            return None  # inside cwd, always OK

        if self.mode == "block":
            return (
                f"Access denied: '{path}' is outside the working directory "
                f"({self.cwd}). This operation is not allowed."
            )

        notes = _notes.get()
        if notes is not None and str(resolved) not in self._noted_paths:
            self._noted_paths.add(str(resolved))
            notes.append(
                f"Note: '{path}' is outside the working directory ({self.cwd})."
            )
        return None


# -- Binary File Detection -------------------------------------------------

# File extensions known to be binary
_BINARY_EXTENSIONS: set[str] = {
    ".png",
    ".jpg",
    ".jpeg",
    ".gif",
    ".bmp",
    ".ico",
    ".webp",
    ".tiff",
    ".tif",
    ".psd",
    ".raw",
    ".heif",
    ".heic",
    ".avif",
    ".pdf",
    ".doc",
    ".docx",
    ".xls",
    ".xlsx",
    ".ppt",
    ".pptx",
    ".zip",
    ".tar",
    ".gz",
    ".bz2",
    ".xz",
    ".7z",
    ".rar",
    ".zst",
    ".exe",
    ".dll",
    ".so",
    ".dylib",
    ".bin",
    ".o",
    ".a",
    ".pyc",
    ".pyo",
    ".class",
    ".whl",
    ".egg",
    ".db",
    ".sqlite",
    ".sqlite3",
    ".woff",
    ".woff2",
    ".ttf",
    ".otf",
    ".eot",
    ".mp3",
    ".mp4",
    ".wav",
    ".flac",
    ".ogg",
    ".avi",
    ".mov",
    ".mkv",
    ".webm",
    ".m4a",
    ".m4v",
    ".aac",
    ".kvault",
}

# Byte values NOT counted as control characters when content-sampling:
# backspace/tab/LF/VT/FF/CR (0x08–0x0D), ESC (0x1B), and everything
# from 0x20 up (printable ASCII + all high bytes, so UTF-8 is safe).
_SAMPLING_ALLOWED_BYTES = bytes(range(0x08, 0x0E)) + b"\x1b" + bytes(range(0x20, 0x100))


# How much of the start of a file says whether it is text.
SAMPLE_BYTES = 8192


def has_binary_name(path: Path) -> bool:
    """Whether the extension of ``path`` is one of a format that is no text."""
    return path.suffix.lower() in _BINARY_EXTENSIONS


def is_binary_file(path: str | Path, sample_size: int = SAMPLE_BYTES) -> bool:
    """Detect if a file is binary.

    Uses two checks:
    1. Extension against a known binary list.
    2. Content sampling: if >10% of bytes in the first ``sample_size``
       bytes are non-printable, the file is binary.

    Returns True if the file appears to be binary.
    """
    p = Path(path)

    if has_binary_name(p):
        return True

    # Content sampling
    try:
        with open(p, "rb") as f:
            chunk = f.read(sample_size)
    except OSError:
        return False  # can't read, let the caller handle it
    return looks_binary(chunk)


def looks_binary(chunk: bytes) -> bool:
    """Whether the first bytes of a file say that it is no text."""
    if not chunk:
        return False  # empty file is not binary

    # Null byte check: of the text files only UTF-16 has null bytes.
    if b"\x00" in chunk:
        return utf16_of(chunk) is None

    # High ratio of control characters (excluding common whitespace + ANSI
    # escape) suggests binary. UTF-8 high bytes (0x80+) are NOT counted.
    # translate() drops the allowed bytes in one C pass; the length of
    # what remains is exactly the per-byte count ``b < 0x08 or
    # (0x0E <= b <= 0x1F and b != 0x1B)`` — same semantics, no Python
    # loop per byte.
    control = len(chunk.translate(None, _SAMPLING_ALLOWED_BYTES))
    return control / len(chunk) > 0.10
