"""The worker that this process runs, and whether it starts at login."""

import os
import threading
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from kohakuterrarium.serving.at_login.worker import LoginStart


@dataclass(frozen=True)
class RunningHere:
    """A worker as it was started: its folder, settings and first environment."""

    home: Path
    settings: Mapping[str, Any]
    environment: Mapping[str, str] = field(default_factory=lambda: dict(os.environ))


_worker: RunningHere | None = None
# One change of the entry and its files at a time.
_changing = threading.Lock()


def set_worker(worker: RunningHere | None) -> None:
    """Say which worker this process runs."""
    global _worker
    _worker = worker


def state() -> dict[str, Any]:
    """Whether the worker starts at login; ``gone`` names a file its entry misses.

    Not ``supported`` for a process that is no worker, and on Linux where its user has
    no systemd, as in a container or a unit of the whole system.
    """
    start = LoginStart(_worker.home) if _worker else None
    if start is None or start.entries is None:
        return {"supported": False, "on": False, "gone": ""}
    on = start.is_on()
    return {"supported": True, "on": on, "gone": start.missing() if on else ""}


def switch(on: bool) -> dict[str, Any]:
    """Switch the start at login; this process runs on. Returns the new state."""
    with _changing:
        if state()["supported"]:
            start = LoginStart(_worker.home)
            if on:
                start.on(_worker.settings, _worker.environment)
            else:
                start.off()
        return state()


def renew_token(token: str) -> None:
    """Use ``token`` from the next start at login on."""
    with _changing:
        if state()["on"]:
            LoginStart(_worker.home).keep_settings({"host_token": token})


__all__ = ["RunningHere", "renew_token", "set_worker", "state", "switch"]
