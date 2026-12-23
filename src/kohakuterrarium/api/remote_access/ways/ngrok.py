"""The fixed address of an ngrok account."""

from collections.abc import Awaitable, Callable
from pathlib import Path

from kohakuterrarium.api.remote_access.ways.base import WayError
from kohakuterrarium.api.remote_access.ways.setup.ngrok import NgrokSetup
from kohakuterrarium.api.remote_access.ways.tunneled import TunneledWay, wait_for_name
from kohakuterrarium.serving.tunnel.installed import installed_program
from kohakuterrarium.serving.tunnel.ngrok.agent import NgrokReader, ngrok_command


class NgrokWay(TunneledWay):
    """Reach KT from anywhere through the ngrok program the user installed."""

    id = "ngrok"

    def __init__(
        self,
        folder: Path,
        name_known: Callable[[str], Awaitable[None]] = wait_for_name,
        find: Callable[[str], str | None] = installed_program,
    ) -> None:
        super().__init__(name_known)
        self.setup = NgrokSetup(folder / "ngrok")
        self._find = find

    def missing(self) -> str | None:
        if self._find("ngrok") is None:
            return "ngrok_missing"
        return "setup_needed" if self.setup.step() else None

    def program(self) -> Path:
        found = self._find("ngrok")
        if found is None:
            raise WayError("ngrok_missing")
        return Path(found)

    def command(self, program: Path, port: int) -> list[str]:
        wanted = self.setup.wanted_address()
        return ngrok_command(str(program), port, self.setup.config, wanted)

    def reader(self) -> NgrokReader:
        return NgrokReader(self.setup.key())

    def opened(self, origin: str) -> None:
        self.setup.opened(origin)


__all__ = ["NgrokWay"]
