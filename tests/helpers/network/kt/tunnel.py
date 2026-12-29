"""The ``kt`` command on a computer whose tunnels lead to it from this computer only.

The temporary way gets another port each time it opens; the one with a fixed address has
the port of ``KT_TEST_FIXED_PORT``. Nothing is started at a login here.
"""

import os
import runpy

from kohakuterrarium.api.remote_access.ways import all as ways
from kohakuterrarium.api.remote_access.ways.base import Line
from kohakuterrarium.hosting.at_login import worker


class Way:
    """A tunnel that is the entrance itself."""

    serves = ("devices", "agents", "machines")
    download = setup = None

    def __init__(self, name: str, port: int, host: str = "127.0.0.1") -> None:
        """``host`` is what the address calls this computer: browsers keep the logins of
        each name apart."""
        self.id, self._host = name, host
        self.experimental = self.temporary = not port
        self.reopens = bool(port)
        self._port = port

    def missing(self) -> None:
        return None

    def guest(self) -> None:
        return None

    def listen_at(self) -> tuple[str, int]:
        return "127.0.0.1", self._port

    async def connect(self, listener) -> Line:
        origin = f"http://{self._host}:{listener.port}"
        return Line(origin, origin)


def tunnels(_folder) -> tuple[Way, ...]:
    fixed = int(os.environ.get("KT_TEST_FIXED_PORT", "0"))
    named = (Way("cloudflare_fixed", fixed),) if fixed else ()
    return Way("cloudflare_quick", 0), *named


if __name__ == "__main__":
    ways.all_ways = tunnels
    worker.login_entries = lambda: None
    runpy.run_module("kohakuterrarium", run_name="__main__", alter_sys=True)
