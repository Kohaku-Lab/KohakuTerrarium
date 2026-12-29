"""Joining a host step by step, while a page watches."""

import asyncio
import platform
from dataclasses import replace
from typing import Any

from kohakuterrarium.machines.joined.asking import (
    Asked,
    address_in,
    answer_to,
    ask,
    check,
    tell_left,
)
from kohakuterrarium.machines.joined.errors import JoinError
from kohakuterrarium.machines.joined.places import (
    Place,
    goes_on_as,
    keep,
    known_as,
    pairings,
    place_of,
    places,
)
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


class JoiningOthers:
    """The hosts this computer joined, and the one it is asking now."""

    def __init__(self) -> None:
        self._asked: Asked | None = None
        self._waiting: asyncio.Task[None] | None = None
        # How the last try ended, when it did not lead to a pairing.
        self._failed: JoinError | None = None

    async def overview(self) -> dict[str, Any]:
        """The joined hosts, and the number to compare while one is asked."""
        rows = await asyncio.to_thread(lambda: [one.row() for one in places()])
        asked = self._asked
        failed = self._failed
        return {
            "hosts": [row for row in rows if row is not None],
            "asking": {"number": asked.number, "host": asked.host} if asked else None,
            "failed": (
                {"reason": failed.reason, "detail": failed.detail} if failed else None
            ),
        }

    async def ask(self, address: str, code: str, name: str = "") -> None:
        """Bring a code to a host; :meth:`overview` has the number then."""
        await self.give_up()
        ids = await asyncio.to_thread(lambda: (pairings(), known_as(), goes_on_as()))
        name = name.strip() or platform.node().strip() or "machine"
        self._asked = await ask(address, code, name, *ids)
        self._waiting = asyncio.create_task(self._wait(self._asked))

    async def _wait(self, asked: Asked) -> None:
        try:
            joined, name = await answer_to(asked)
            await asyncio.to_thread(lambda: keep(joined, name).run())
        except JoinError as exc:
            self._failed = exc
        except OSError as exc:
            logger.exception("the worker of a new host did not start")
            self._failed = JoinError("not_started", str(exc))
        finally:
            if self._asked is asked:
                self._asked = None

    async def give_up(self) -> None:
        """Ask no more, and forget how the last try ended."""
        waiting, self._waiting = self._waiting, None
        if waiting is not None:
            waiting.cancel()
            await asyncio.gather(waiting, return_exceptions=True)
        self._asked = self._failed = None

    async def move(self, pairing: str, typed: str) -> None:
        """Take over the new address of a host once it proved there that it is the same.

        Raises :class:`JoinError`.
        """
        place = await self._place(pairing)
        await move(place, typed)

    async def join_again(self, pairing: str) -> None:
        """Come back after the user of the host disconnected this computer, or after the
        worker ended here."""
        place = await self._place(pairing)
        await asyncio.to_thread(place.join_again)

    async def switch_login(self, pairing: str, on: bool) -> None:
        """Whether the worker joins again whenever the user logs in to this computer."""
        place = await self._place(pairing)
        await asyncio.to_thread(place.switch_login, on)

    async def leave(self, pairing: str) -> bool:
        """Be no machine of that host any more; whether the host ended the pairing too."""
        _ended, is_told = await leave(await self._place(pairing))
        return is_told

    async def _place(self, pairing: str) -> Place:
        place = await asyncio.to_thread(place_of, pairing)
        if place is None:
            raise JoinError("not_joined")
        return place


async def leave(place: Place) -> tuple[bool, bool]:
    """Be no machine of a host any more: whether the worker ended, which one in a terminal
    does there, and whether the host ended the pairing. Else its user has to remove it.
    """
    row = await asyncio.to_thread(place.row)
    joined = await asyncio.to_thread(place.file.read)
    # First here: a worker that goes on hears from the host that it is over.
    ended = await asyncio.to_thread(place.leave)
    if joined is None or row is None or row["state"] == "removed":
        return ended, True
    return ended, await tell_left(joined, row["name"])


async def move(place: Place, typed: str, *, start: bool = True) -> None:
    """Have a worker look for its host at another address, and with ``start`` run it if it
    is off."""
    joined = await asyncio.to_thread(place.file.read)
    if joined is None:
        raise JoinError("not_joined")
    moved = replace(joined, address=address_in(typed))
    await check(moved, place.name)
    await asyncio.to_thread(place.file.move, moved.address)
    if start and not (await asyncio.to_thread(place.file.state))["runs"]:
        await asyncio.to_thread(place.run)


__all__ = ["JoiningOthers", "leave", "move"]
