"""The terminal, the watch and the ``!`` lines of a creature that works at another place."""

import asyncio
from typing import Any
from uuid import uuid4

from kohakuterrarium.core.hands import hands_of
from kohakuterrarium.errors import KTError
from kohakuterrarium.terrarium.service.node.stream import NodePort
from kohakuterrarium.utils.deferred import deferred

UserLine = deferred("kohakuterrarium.builtins.tools.subprocess.user_line:UserLine")

LIVE = "kohakuterrarium.studio.node.at_place.there.live"


async def carry(hands: Any, port: NodePort, do: str, *, both_ways: bool) -> None:
    """Join ``port`` with a stream there until one of the two ends."""
    stream = await hands.stream(f"{LIVE}:{do}", folder=hands.place.folder)

    async def back() -> None:
        while True:
            await stream.send(await port.receive())

    sending = asyncio.create_task(back()) if both_ways else None
    try:
        while True:
            frame, _ = await stream.receive()
            await port.send(frame)
    except EOFError:
        return
    except KTError as error:
        await port.send({"type": "error", "text": str(error)})
    finally:
        if sending is not None:
            sending.cancel()
        await stream.close()


class LineThere:
    """A ``!`` line of the user at the place of a creature, as :class:`UserLine` is one
    here."""

    def __init__(self, line: str, hands: Any) -> None:
        self.text, self._hands = line, hands
        self._number = uuid4().hex
        self._over = False
        self._lost = ""
        self._stops = False
        self._asked: set[asyncio.Task] = set()

    @property
    def is_running(self) -> bool:
        """Whether it goes on, or a program it started does."""
        return not self._over

    def stop(self) -> None:
        self._stops = True
        task = asyncio.ensure_future(self._stop())
        self._asked.add(task)
        task.add_done_callback(self._asked.discard)

    async def _stop(self) -> None:
        try:
            await self._hands.ask(f"{LIVE}:stop_line", number=self._number)
        except KTError as error:
            self._lost = str(error)

    async def news(self, after: int, seconds: float) -> dict[str, Any]:
        """As :meth:`UserLine.news`."""
        if not self._lost:
            asked = {"number": self._number, "after": after, "seconds": seconds}
            try:
                return await self._hands.ask(f"{LIVE}:line_news", **asked)
            except (KTError, OSError, asyncio.TimeoutError) as error:
                self._lost = str(error) or "no answer"
        ended = {"running": False, "error": self._lost}
        return {"start": after, "text": "", "cursor": after, **ended}

    async def run(self) -> None:
        """Runs the line there. Cancelled, it ends it."""
        given = {"line": self.text, "folder": self._hands.place.folder}
        try:
            if not self._stops:
                await self._hands.ask(f"{LIVE}:run_line", number=self._number, **given)
        except (KTError, OSError) as error:
            self._lost = str(error)
        finally:
            self._over = True


def user_line(agent: Any, line: str, folder: str, *, apart: bool = False) -> Any:
    """A ``!`` line for ``agent``, where its tools work."""
    hands = hands_of(agent)
    return UserLine(line, folder, apart) if hands is None else LineThere(line, hands)


__all__ = ["LineThere", "carry", "user_line"]
