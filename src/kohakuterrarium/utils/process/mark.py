"""Linux and macOS: a mark in the environment of a program, inherited by all it starts.

It finds them also when they made a session of their own. Not found is a program that
clears its environment, and on macOS one that belongs to the system.
"""

import os
import signal
import subprocess
import sys
import time
from collections.abc import Mapping
from pathlib import Path
from uuid import uuid4

from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

MARK = "KT_STARTED_AS"
_GRACE_SECONDS = 3.0
_LOOK_SECONDS = 0.05
_LIST_SECONDS = 10


def with_mark(env: Mapping[str, str]) -> tuple[dict[str, str], str]:
    """``env`` for a program, and the mark of it."""
    mark = uuid4().hex
    return {**env, MARK: mark}, mark


def marked(mark: str) -> set[int]:
    """The processes with this mark. Blocking."""
    said = f"{MARK}={mark}"
    if sys.platform in ("linux", "android"):
        return _in_proc(said.encode())
    return _in_ps(said)


def _in_proc(said: bytes) -> set[int]:
    found = set()
    for place in Path("/proc").glob("[0-9]*/environ"):
        try:
            if said in place.read_bytes():
                found.add(int(place.parent.name))
        except OSError:
            # Somebody else's, or it has just ended.
            continue
    return found


def _in_ps(said: str) -> set[int]:
    try:
        listed = subprocess.run(
            ["/bin/ps", "-axEww", "-o", "pid=,command="],
            capture_output=True,
            text=True,
            errors="replace",
            timeout=_LIST_SECONDS,
        ).stdout
    except (OSError, subprocess.SubprocessError) as exc:
        logger.warning("programs not listed", error=str(exc))
        return set()
    return {int(line.split(None, 1)[0]) for line in listed.splitlines() if said in line}


def end_marked(mark: str) -> bool:
    """End every process with this mark; whether none is left. Blocking."""
    for how in (signal.SIGTERM, getattr(signal, "SIGKILL", signal.SIGTERM)):
        until = time.monotonic() + _GRACE_SECONDS
        if not (there := marked(mark)):
            return True
        for pid in there:
            try:
                os.kill(pid, how)
            except (ProcessLookupError, PermissionError):
                continue
        while time.monotonic() < until:
            if not marked(mark):
                return True
            time.sleep(_LOOK_SECONDS)
    return False


__all__ = ["MARK", "end_marked", "marked", "with_mark"]
