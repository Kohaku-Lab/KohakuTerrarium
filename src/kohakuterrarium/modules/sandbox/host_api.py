"""Ports of the KohakuTerrarium API servers sharing this config directory.

A server announces the port it listens on. A sandbox reads every live
announcement, so a confined creature cannot drive the API that hosts it or
the API of a sibling server on the same machine.
"""

import atexit
import os
from pathlib import Path

from kohakuterrarium.utils.config_dir import config_path
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

_announced: set[int] = set()


def _announcements() -> Path:
    """The announcement folder; only :func:`announce` creates it."""
    return config_path() / "runtime" / "host-api"


def _entry(port: int) -> Path:
    return _announcements() / f"{os.getpid()}-{port}"


def announce(port: int) -> None:
    """Record that this process serves the API on ``port`` until it exits."""
    if port in _announced:
        return
    _announced.add(port)
    try:
        _announcements().mkdir(parents=True, exist_ok=True)
        _entry(port).touch()
    except OSError as exc:
        logger.warning("Host API port not announced", port=port, error=str(exc))
        return
    atexit.register(withdraw, port)


def withdraw(port: int) -> None:
    """Drop this process's announcement of ``port``."""
    _announced.discard(port)
    try:
        _entry(port).unlink(missing_ok=True)
    except OSError:
        pass


def _alive(pid: int) -> bool:
    """Whether ``pid`` names a running process (assumed so on Windows)."""
    if os.name == "nt":
        return True
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except OSError:
        return True
    return True


def ports() -> tuple[int, ...]:
    """Every port a live API server has announced, this process's included."""
    found = set(_announced)
    try:
        entries = list(_announcements().iterdir())
    except OSError:
        entries = []
    for entry in entries:
        pid, _, port = entry.name.partition("-")
        if not (pid.isdigit() and port.isdigit()):
            continue
        if _alive(int(pid)):
            found.add(int(port))
        else:
            try:
                entry.unlink(missing_ok=True)
            except OSError:
                pass
    return tuple(sorted(found))
