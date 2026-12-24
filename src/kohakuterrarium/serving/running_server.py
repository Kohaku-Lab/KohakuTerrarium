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
    """A server as it was started: its folder, its options, and a lab token given by hand."""

    home: Path
    options: Sequence[str] = ()
    lab_token: str = field(default="", repr=False)

    @classmethod
    def of(cls, given: Mapping[str, Any]) -> "RunningServer":
        """The one that :attr:`given` describes, in another process of this computer."""
        return cls(Path(given["home"]), tuple(given["options"]), given["lab_token"])

    @property
    def given(self) -> dict[str, Any]:
        """Itself as plain data; it holds a token."""
        return {
            "home": str(self.home),
            "options": list(self.options),
            "lab_token": self.lab_token,
        }

    def state(self) -> dict[str, Any]:
        """The state of its start at login."""
        return server_start.ServerStart(self.home).state()

    def switch(self, on: bool) -> dict[str, Any]:
        """Switch the start at login; the server runs on. Returns the new state."""
        start = server_start.ServerStart(self.home)
        with _changing:
            if start.entries is not None:
                if on:
                    start.on(self.options, self._environment())
                else:
                    start.off()
        return self.state()

    def _environment(self) -> dict[str, str]:
        """That of the server, which its node processes have as well."""
        token = {"KT_LAB_TOKEN": self.lab_token} if self.lab_token else {}
        return {**os.environ, **token}


__all__ = ["RunningServer", "start_options"]
