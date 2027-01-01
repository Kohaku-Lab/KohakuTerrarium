"""A file that says who has something, also between computers that share the folder.

Locks and clocks of a network share are not to be trusted from one computer to the other.
So the holder counts up in the file, and somebody on another computer watches whether the
count goes on, by its own clock. Who finds that the file names somebody else has lost it.
"""

import json
import os
import platform
import threading
import time
from contextlib import suppress
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from typing import Any

from kohakuterrarium.utils.file.atomic import read_all, write_json
from kohakuterrarium.utils.process.identity import Match, identity, match

# How often the holder counts, and after how long without a count it is gone.
COUNT_SECONDS = 20.0
SILENT_SECONDS = 70.0
_MACHINE_IDS = (Path("/etc/machine-id"), Path("/var/lib/dbus/machine-id"))


class Held(Enum):
    """Who has it, as seen from here."""

    NOBODY = "nobody"
    HERE = "here"
    # The file names another computer; :class:`Watch` finds out whether it is alive.
    ELSEWHERE = "elsewhere"


def read_claim(path: Path) -> dict[str, Any]:
    """What the holder wrote; empty without one (blocking)."""
    with suppress(OSError, ValueError):
        found = json.loads(read_all(Path(path), encoding="utf-8"))
        if isinstance(found, dict):
            return found
    return {}


def held(claim: dict[str, Any]) -> Held:
    """Where the holder of ``claim`` is, whose process is looked for here (blocking)."""
    if not claim:
        return Held.NOBODY
    if any(claim.get(name) != value for name, value in _here().items()):
        return Held.ELSEWHERE
    pid, since = int(claim.get("pid") or 0), float(claim.get("since") or 0)
    recorded = datetime.fromtimestamp(since, timezone.utc)
    same = match(pid, claim.get("process"), recorded) is Match.SAME
    return Held.HERE if same else Held.NOBODY


def _here() -> dict[str, str]:
    machine = ""
    for file in _MACHINE_IDS:
        with suppress(OSError):
            machine = machine or read_all(file, encoding="ascii").strip()
    return {"host": platform.node(), "machine": machine}


class Claim:
    """What this process has; methods block, and may be called in any thread."""

    def __init__(self, path: Path) -> None:
        self.path = Path(path)
        self._mine: dict[str, Any] = {}
        # A count that is under way when it is released must not write the file again.
        self._lock = threading.Lock()

    def take(self, **facts: Any) -> None:
        """Have it from now on, whoever had it. ``facts`` stand in the file too."""
        with self._lock:
            pid, before = os.getpid(), int(read_claim(self.path).get("turn") or 0)
            self._mine = {
                **facts,
                **_here(),
                "pid": pid,
                "process": identity(pid) or "",
                "since": time.time(),
                # Of two holders the later one keeps it.
                "turn": max(before + 1, int(time.time())),
                "count": 0,
            }
            write_json(self.path, self._mine)

    def renew(self, **facts: Any) -> bool:
        """Count on; False when it is released or somebody else has it by now. Raises
        ``OSError`` when the file cannot be read, ``FileNotFoundError`` when it is gone.
        """
        with self._lock:
            if not self._mine:
                return False
            now = json.loads(read_all(self.path, encoding="utf-8"))
            if not self._is_mine(now) and now["turn"] >= self._turn:
                self._mine = {}
                return False
            self._mine |= {**facts, "count": self._mine["count"] + 1}
            write_json(self.path, self._mine)
            return True

    def release(self) -> None:
        """Have it no more; the file of another holder stays."""
        with self._lock:
            if self._mine and self._is_mine(read_claim(self.path)):
                self.path.unlink(missing_ok=True)
            self._mine = {}

    @property
    def _turn(self) -> int:
        return self._mine["turn"]

    def _is_mine(self, claim: dict[str, Any]) -> bool:
        names = ("host", "machine", "pid", "process", "turn")
        return all(claim.get(name) == self._mine[name] for name in names)


class Watch:
    """Looks whether a holder on another computer goes on counting."""

    def __init__(self) -> None:
        self._last: tuple[Any, ...] | None = None
        self._since = 0.0

    def is_gone(self, claim: dict[str, Any]) -> bool:
        """Whether there is none, or none that counted for ``SILENT_SECONDS``."""
        if not claim:
            return True
        seen = tuple(claim.get(name) for name in ("host", "machine", "turn", "count"))
        if seen != self._last:
            self._last, self._since = seen, time.monotonic()
        return time.monotonic() - self._since > SILENT_SECONDS


__all__ = [
    "COUNT_SECONDS",
    "Claim",
    "Held",
    "SILENT_SECONDS",
    "Watch",
    "held",
    "read_claim",
]
