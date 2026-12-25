"""
File safety guards for tool operations.

Provides three independent guards used by file-manipulating tools:

1. **Read state tracking**: Records which files the model has read,
   enforces read-before-write/edit, detects staleness via mtime.
2. **Path boundary check**: Notes or blocks access to files outside
   the agent's working directory. A noted path is used normally; the
   tool result says once that it lies outside.
3. **Binary file detection**: Prevents reading/editing binary files
   that would produce garbled output.
"""

import os
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from kohakuterrarium.utils.file.path import real_path
from kohakuterrarium.utils.file.scope import Access, Refusal
from kohakuterrarium.utils.file.text.encoding import utf16_of
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


# -- File Read State -------------------------------------------------------


@dataclass(slots=True)
class FileReadRecord:
    """Record of a file read by the agent."""

    path: str  # resolved absolute path
    mtime_ns: int  # os.stat st_mtime_ns at read time
    partial: bool  # True if offset/limit was used
    timestamp: float  # wall-clock time of read (time.time())


class FileReadState:
    """Tracks which files the agent has read and when.

    Used by write/edit tools to enforce read-before-write and
    detect staleness (file modified since last read).
    """

    def __init__(self) -> None:
        self._records: dict[str, FileReadRecord] = {}

    def record_read(
        self,
        path: str,
        mtime_ns: int,
        partial: bool,
        timestamp: float,
    ) -> None:
        """Record that a file was read."""
        resolved = str(Path(path).resolve())
        self._records[resolved] = FileReadRecord(
            path=resolved,
            mtime_ns=mtime_ns,
            partial=partial,
            timestamp=timestamp,
        )

    def get(self, path: str) -> FileReadRecord | None:
        """Get the read record for a path, or None if never read."""
        resolved = str(Path(path).resolve())
        return self._records.get(resolved)

    def clear(self) -> None:
        """Clear all read records."""
        self._records.clear()


def check_read_before_write(
    file_read_state: FileReadState | None,
    path: str,
) -> str | None:
    """Check if a file was read before attempting to write/edit it.

    Returns an error message string if the guard fails, or None if OK.
    This is a HARD guard: the tool should return this as an error.

    Rules:
    - New file (does not exist on disk): always allowed
    - Existing file, never read: blocked
    - Existing file, read but mtime changed: blocked (stale)
    - Existing file, read, mtime matches: allowed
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

    # Check staleness via mtime
    try:
        current_mtime_ns = os.stat(resolved).st_mtime_ns
    except OSError:
        return None  # can't stat, let the write attempt handle it

    if current_mtime_ns != record.mtime_ns:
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
        self.cwd = str(Path(cwd).resolve())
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


def is_binary_file(path: str | Path, sample_size: int = 8192) -> bool:
    """Detect if a file is binary.

    Uses two checks:
    1. Extension against a known binary list.
    2. Content sampling: if >10% of bytes in the first ``sample_size``
       bytes are non-printable, the file is binary.

    Returns True if the file appears to be binary.
    """
    p = Path(path)

    # Extension check
    if p.suffix.lower() in _BINARY_EXTENSIONS:
        return True

    # Content sampling
    try:
        with open(p, "rb") as f:
            chunk = f.read(sample_size)
    except OSError:
        return False  # can't read, let the caller handle it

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
