"""The machines' side of the switch: a way in for workers of another network."""

import asyncio
from collections.abc import Callable
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path
from secrets import compare_digest
from typing import TYPE_CHECKING, Any

from starlette.types import ASGIApp, Receive, Scope, Send

from kohakuterrarium.api.remote_access.audience import Audience
from kohakuterrarium.api.remote_access.entrance.gate import EntranceGate
from kohakuterrarium.api.remote_access.pairing.desk import (
    PairingDesk,
    PairingRequest,
    shown,
)
from kohakuterrarium.laboratory._internal.handshake import read_hello, refuse_token
from kohakuterrarium.laboratory._internal.protocol import is_node_name
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.logging import get_logger

if TYPE_CHECKING:
    from kohakuterrarium.api.machines.paired.paired import PairedMachines
    from kohakuterrarium.api.remote_access.opening import Opening

make_paired = deferred("kohakuterrarium.api.machines.paired.paired:PairedMachines")
shown_address = deferred("kohakuterrarium.laboratory.pairing.address:shown")
is_public_key = deferred("kohakuterrarium.laboratory.pairing.keys:is_public_key")
public_of = deferred("kohakuterrarium.laboratory.pairing.keys:public_of")
make_door = deferred("kohakuterrarium.api.remote_access.machines.door:MachinesDoor")

logger = get_logger(__name__)

HELLO_SECONDS = 3.0
# How many visitors may be on their way to prove themselves at a time.
MOST_VISITORS = 32
_LONGEST_NAME = 64


@dataclass(frozen=True)
class _Asking:
    """The machine that brought the code: what it is kept with once it is allowed."""

    key: str
    before: tuple[str, ...]
    computers: tuple[str, ...]
    again: tuple[str, ...]


def _words(given: Any) -> tuple[str, ...]:
    return tuple(str(one)[:64] for one in given) if isinstance(given, list) else ()


class Machines(Audience):
    """Workers that were allowed once by a code and a number, and nothing else."""

    kind = "machines"
    lends_hands = False

    def __init__(
        self,
        folder: Path,
        changed: Callable[[], None],
        app_state: Any,
        opened: Callable[[bool], None],
    ) -> None:
        super().__init__(folder / "reopen-machines.json")
        self.desk = PairingDesk(changed)
        self._folder, self._app = folder, app_state
        self._changed = changed
        # Told whether machines may come in from now on.
        self._opened = opened
        # Whom a machine that brings the shown code is for: None is who allows it.
        self._for: int | None = None
        self._account: int | None = None
        self._asking: _Asking | None = None
        # Ticket, address and pairing of the last machine, for one that did not hear the
        # answer.
        self._given: tuple[str, str, dict[str, Any]] | None = None
        # Every line and the address it came to.
        self._lines: dict[Any, str] = {}
        # Those on their way to prove who they are, the first one first, and what brings
        # each there. One that names a pairing which is here is no stranger any more.
        self._visitors: dict[Any, asyncio.Task[None]] = {}
        self._strangers: list[Any] = []

    @cached_property
    def paired(self) -> "PairedMachines":
        """The machines that were let in."""
        return make_paired(self._app, self._folder)

    async def stop(self) -> None:
        """The server ends."""
        if "paired" in self.__dict__:
            await self.paired.stop()

    # As an audience

    async def welcome(self, opening: "Opening", asked: bool) -> None:
        self._opened(True)
        # A machine that waits for its answer came by another address.
        if asked and self.desk.request is None:
            self.new_code()

    async def say_goodbye(self, opening: "Opening", code: int) -> bool:
        return await self._end_lines(opening.origin)

    async def gone(self, opening: "Opening", place: str | None) -> None:
        await self._end_lines(opening.origin)
        self.desk.leave(opening.origin, last=not self.has_others(opening))
        if self._given is not None and self._given[1] == opening.origin:
            self._given = None

    async def closed(self, opening: "Opening") -> None:
        if not self.has_others(opening):
            self.desk.clear()
            self._opened(False)

    async def _end_lines(self, address: str | None) -> bool:
        lines = [line for line, at in self._lines.items() if at == address]
        await asyncio.gather(*(one.close() for one in lines), return_exceptions=True)
        return bool(lines)

    def door(
        self, inner: ASGIApp, gate: EntranceGate, is_on: Callable[[], bool]
    ) -> ASGIApp:
        """What stands in front of ``inner`` and answers machines while ``is_on``."""
        doors: list[ASGIApp] = []

        async def app(scope: Scope, receive: Receive, send: Send) -> None:
            if not doors:
                doors.append(make_door(inner, gate, self, is_on))
            await doors[0](scope, receive, send)

        return app

    # Pairing

    def new_code(self, account: int | None = None) -> None:
        """Show a code for one machine, of ``account`` or of who allows it."""
        self._for, self._given = account, None
        self.desk.new_code()

    def claim(self, body: dict[str, Any], address: str) -> PairingRequest | None:
        """Use the code up for the machine that sent ``body`` to ``address``; None for a
        wrong one."""
        key, name = str(body.get("key", "")), str(body.get("name", "")).strip()
        if not is_public_key(key):
            return None
        name = name[:_LONGEST_NAME].strip()
        name = name if is_node_name(name) else "machine"
        request = self.desk.claim(str(body.get("code", "")), name, at=address)
        if request is not None:
            ids = (_words(body.get(part)) for part in ("before", "computers", "again"))
            self._asking = _Asking(key, *ids)
        return request

    def answer(self, request_id: str, allow: bool, by: int | None) -> bool:
        """Allow or refuse the machine that waits; it is ``by``'s unless the code was for
        another account."""
        if not self.desk.answer(request_id, allow):
            return False
        self._account = self._for if self._for is not None else by
        return True

    async def look(self, ticket: str, address: str) -> dict[str, Any]:
        """What the machine with ``ticket`` hears; when it is allowed, its pairing."""
        if self._given is not None and self._given[1] == address:
            given, _, said = self._given
            if compare_digest(ticket.encode("utf-8", "replace"), given.encode()):
                return said
        request, asking = self.desk.look_at(ticket, address), self._asking
        if request is None or asking is None:
            return {"state": "gone"}
        if request.answer != "allowed":
            return {"state": request.answer}
        machine = await self.paired.pair(
            request.device,
            asking.key,
            self._account,
            address,
            asking.before,
            asking.computers,
            asking.again,
        )
        logger.info("Machine paired", client_name=machine.name)
        said = {
            "state": "allowed",
            "id": machine.id,
            "name": machine.name,
            "host_key": public_of(await self.paired.host_key()),
        }
        self._given = (ticket, address, said)
        self._changed()
        return said

    async def serve(self, line: Any, address: str) -> None:
        """Hold the line of one machine until it ends."""
        if not self._make_room():
            await line.turn_away()
            return
        self._lines[line] = address
        greeting = asyncio.create_task(self._greet(line, address))
        self._visitors[line] = greeting
        self._strangers.append(line)
        try:
            await asyncio.wait({greeting})
            self._part(line)
            if greeting.cancelled():
                logger.debug("a visitor at the line of machines made room for another")
                return
            greeting.result()
            self._changed()
            await line.ended()
        except asyncio.TimeoutError:
            logger.debug("a visitor at the line of machines said nothing")
        finally:
            greeting.cancel()
            self._part(line)
            await line.close()
            self._lines.pop(line, None)
            self._changed()

    def _make_room(self) -> bool:
        """Whether one more may come; for that the stranger who is here longest goes."""
        if len(self._visitors) < MOST_VISITORS:
            return True
        if not self._strangers:
            return False
        first = self._strangers.pop(0)
        self._visitors.pop(first).cancel()
        return True

    def _part(self, line: Any) -> None:
        """The visitor is in, or gone."""
        self._visitors.pop(line, None)
        if line in self._strangers:
            self._strangers.remove(line)

    async def _greet(self, line: Any, address: str) -> None:
        await line.accept()
        hello = await asyncio.wait_for(read_hello(line), HELLO_SECONDS)
        if hello is None:
            return
        if not hello.pairing:
            # A pass code is good in the user's own network only.
            await refuse_token(line, hello)
            return
        if await self.paired.is_known(hello.pairing) and line in self._strangers:
            self._strangers.remove(line)
        await self.paired.let_in(line, hello, address)

    async def remove(self, machine_id: str) -> dict[str, Any] | None:
        """Take one machine away for good; None for one that was not here.

        ``knows_code`` names it and its account when it can still come in with the pass
        code that is good now.
        """
        known = await self.paired.remove(machine_id)
        self._changed()
        if known is None:
            return None
        knows = await self.paired.knows_code(known)
        told = {"name": known.name, "account": known.account}
        return {"knows_code": told if knows else None}

    def status(self) -> dict[str, Any]:
        """What the page shows of this side."""
        return {
            "state": self.state,
            "way": self.way,
            "address": self.origin,
            "address_shown": shown_address(self.origin) if self.origin else "",
            "reason": self.reason,
            "reason_detail": self.detail,
            "openings": self.rows(),
            "code": self._shown_code(),
            "code_voided": self.desk.voided,
            "machines": self.paired.rows(),
        }

    def _shown_code(self) -> dict[str, Any] | None:
        code, openings = self.desk.code, self.open_now()
        if code is None or not openings:
            return None
        links = [
            {
                "way": opening.way.id,
                "address": (address := shown_address(opening.origin)),
                "command": f"kt join {address} {shown(code)}",
            }
            for opening in openings
        ]
        return {
            "text": shown(code),
            "address": links[0]["address"],
            "command": links[0]["command"],
            "links": links,
            "seconds_left": self.desk.seconds_left(),
        }


__all__ = ["Machines"]
