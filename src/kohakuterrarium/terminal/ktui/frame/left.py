"""What commands of the session left running, such as a test server, and ending it."""

import time
from typing import TYPE_CHECKING, Any

from kohakuterrarium.studio.sessions.creature.left_running import left_running
from kohakuterrarium.terminal.ktui.format import clock, one_line
from kohakuterrarium.terminal.ktui.words import say
from kohakuterrarium.terrarium.service.service import LocalTerrariumService
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.network.address import named

if TYPE_CHECKING:
    from kohakuterrarium.terminal.ktui.shell.shell import KtuiShell

logger = get_logger(__name__)

# read at most this often (seconds)
EVERY = 5.0


class LeftRunning:
    """``rows`` is what the last read found, the oldest first; it is read in the background."""

    def __init__(self, shell: "KtuiShell") -> None:
        self.shell = shell
        self.rows: list[dict[str, Any]] = []
        self._at = 0.0
        self._task: Any = None

    def poll(self) -> None:
        """Starts a read when the last one is old; the shell is drawn again when it changed."""
        busy = self._task is not None and not self._task.done()
        if busy or time.monotonic() - self._at < EVERY:
            return
        self._at = time.monotonic()
        self._task = self.shell.spawn(self.read())

    async def read(self) -> None:
        try:
            rows = await self._listed()
        except Exception as exc:  # noqa: BLE001 - the last list stands
            logger.debug("programs left running not listed", error=str(exc))
            return
        if rows != self.rows:
            self.rows = rows
            self.shell.refresh()

    async def _listed(self) -> list[dict[str, Any]]:
        engine = self.shell.engine
        if getattr(engine, "keeps_running", False):
            session = engine.session
            return await session.get(
                f"/api/sessions/{named(session.session_id)}/left-running"
            )
        graph = self.shell.focused.creature.graph_id
        return await left_running(LocalTerrariumService(engine), graph)

    def find(self, left_id: str) -> dict[str, Any] | None:
        return next((row for row in self.rows if row["id"] == left_id), None)

    async def end(self, left_id: str) -> None:
        """End one. Raises when it does not."""
        row, engine = self.find(left_id), self.shell.engine
        if row is None:
            return
        self.shell.app.notify(say("stopping {name}", name=title_of(row)), "info")
        ended: bool | None = True
        if getattr(engine, "keeps_running", False):
            session = engine.session
            path = f"/api/sessions/{named(session.session_id)}/left-running/{named(left_id)}/end"
            await session.post(path, params={"node": row["node"]})
        else:
            ended = await engine.left_running.end(left_id)
        if ended is False:
            raise RuntimeError(say("it does not end"))
        await self.read()


def title_of(row: dict[str, Any]) -> str:
    return one_line(row["command"], 60)


def whose(row: dict[str, Any]) -> str:
    """The creature that started it, and for how long it runs."""
    name = row["creature"]
    if not row["open"]:
        name = say("{name}, conversation closed", name=name)
    elif not row["here"]:
        name = say("{name}, who is gone", name=name)
    return f"{name} · {clock(max(0.0, time.time() - row['since']))}"


__all__ = ["LeftRunning", "title_of", "whose"]
