"""How a running server was started, and with that the switch of its start at login."""

import os
import threading
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from kohakuterrarium.utils.deferred import deferred_module

server_start = deferred_module("kohakuterrarium.serving.at_login.server")

# One change of the entry and its files at a time.
_changing = threading.Lock()


def start_options(
    host: str, port: int, log_level: str, mode: str, lab_bind: str
) -> list[str]:
    """These settings of a server as options of ``kt serve start``, without the usual ones."""
    options = []
    for name, value, usual in (
        ("host", host, "127.0.0.1"),
        ("port", port, 8001),
        ("log-level", log_level, "INFO"),
        ("mode", mode, "standalone"),
        ("lab-bind", lab_bind, ""),
    ):
        if value != usual:
            options += [f"--{name}", str(value)]
    return options


@dataclass(frozen=True)
class RunningServer:
    """A server as it was started: its folder, options and first environment."""

    home: Path
    options: Sequence[str] = ()
    environment: Mapping[str, str] = field(default_factory=lambda: dict(os.environ))

    def state(self) -> dict[str, Any]:
        """The state of its start at login."""
        return server_start.ServerStart(self.home).state()

    def switch(self, on: bool) -> dict[str, Any]:
        """Switch the start at login; this server runs on. Returns the new state."""
        start = server_start.ServerStart(self.home)
        with _changing:
            if start.entries is not None:
                if on:
                    start.on(self.options, self.environment)
                else:
                    start.off()
        return self.state()


__all__ = ["RunningServer", "start_options"]
