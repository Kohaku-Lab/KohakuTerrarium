"""Find the Git program and run it with bounded time and output."""

import os
import subprocess
import sys
import threading
import time
from collections.abc import Mapping
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

from kohakuterrarium.errors import KTError

_CHUNK = 64 * 1024


class GitViewError(KTError):
    """A working tree could not be read; ``reason`` is the word clients get."""

    def __init__(self, reason: str, message: str = "") -> None:
        super().__init__(message or reason)
        self.reason = reason


@dataclass(frozen=True)
class GitOutput:
    """What a command printed, and whether it was stopped for printing too much."""

    data: bytes
    truncated: bool
    code: int


class Deadline:
    """Time shared by every command of one request."""

    def __init__(self, seconds: float) -> None:
        self._end = time.monotonic() + seconds

    def remaining(self) -> float:
        left = self._end - time.monotonic()
        if left <= 0:
            raise GitViewError("timeout")
        return left


@lru_cache(maxsize=8)
def _search(path_value: str) -> str | None:
    name = "git.exe" if sys.platform == "win32" else "git"
    for entry in path_value.split(os.pathsep):
        folder = Path(entry.strip('"'))
        # A relative entry would find a program planted in the current folder.
        if not entry or not folder.is_absolute():
            continue
        candidate = folder / name
        if candidate.is_file() and os.access(candidate, os.X_OK):
            return str(_behind_wrapper(candidate))
    return None


def _behind_wrapper(git: Path) -> Path:
    """Return the program Git for Windows' launcher starts, so a kill reaches it."""
    if sys.platform != "win32" or git.parent.name.lower() not in ("cmd", "bin"):
        return git
    for tree in ("mingw64", "clangarm64", "mingw32"):
        real = git.parent.parent / tree / "bin" / "git.exe"
        if real.is_file():
            return real
    return git


def find_git() -> str | None:
    """Return the absolute path of the Git program, or None when there is none."""
    return _search(os.environ.get("PATH", ""))


def _spawn_options() -> dict[str, Any]:
    if sys.platform == "win32":
        return {"creationflags": subprocess.CREATE_NO_WINDOW}
    return {"start_new_session": True}


def run_git(
    args: list[str],
    *,
    cwd: Path,
    env: Mapping[str, str],
    deadline: Deadline,
    limit: int,
    stdin: bytes = b"",
) -> GitOutput:
    """Run Git and return at most ``limit`` bytes of its output.

    The command is killed when the deadline passes or the output is too long.
    """
    git = find_git()
    if git is None:
        raise GitViewError("no_git")
    source = cwd / "stdin"
    source.write_bytes(stdin)
    deadline.remaining()
    with source.open("rb") as feed, (cwd / "stderr").open("wb") as errors:
        try:
            process = subprocess.Popen(
                [git, *args],
                cwd=cwd,
                env=dict(env),
                stdin=feed,
                stdout=subprocess.PIPE,
                stderr=errors,
                **_spawn_options(),
            )
        except OSError as exc:
            raise GitViewError("failed", f"git did not start: {exc}") from exc
        expired = threading.Event()
        timer = None

        def stop() -> None:
            expired.set()
            process.kill()

        try:
            timer = threading.Timer(deadline.remaining(), stop)
            timer.daemon = True
            timer.start()
            data, truncated = _read(process, limit)
            code = process.wait()
        finally:
            if timer is not None:
                timer.cancel()
            process.kill()
            process.wait()
            process.stdout.close()
    if expired.is_set():
        raise GitViewError("timeout")
    if code and not truncated:
        detail = (cwd / "stderr").read_bytes()[:2000].decode("utf-8", "replace")
        raise GitViewError("failed", f"git {args[0]}: {detail.strip()}")
    return GitOutput(data, truncated, code)


def _read(process: subprocess.Popen, limit: int) -> tuple[bytes, bool]:
    parts: list[bytes] = []
    size = 0
    while chunk := process.stdout.read(_CHUNK):
        parts.append(chunk)
        size += len(chunk)
        if size > limit:
            process.kill()
            return b"".join(parts)[:limit], True
    return b"".join(parts), False
