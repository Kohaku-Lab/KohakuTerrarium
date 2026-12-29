"""Everything about the agents of one server: who they are, what they may, what they did."""

import asyncio
import secrets
import time
from collections import defaultdict, deque
from collections.abc import Callable
from dataclasses import dataclass, replace
from pathlib import Path
from functools import cached_property, partial
from typing import TYPE_CHECKING, Any

from starlette.types import ASGIApp

from kohakuterrarium.api._io_executor import run_in_io_executor
from kohakuterrarium.api.remote_access.agents.desk import AgentDesk
from kohakuterrarium.api.remote_access.agents.door import AgentsDoor
from kohakuterrarium.api.remote_access.agents.paths import MCP_PATH
from kohakuterrarium.api.remote_access.agents.store import Agent, AgentStore
from kohakuterrarium.api.remote_access.audience import Audience
from kohakuterrarium.api.remote_access.entrance.address import Address
from kohakuterrarium.api.remote_access.entrance.connections import (
    ENTRANCE_CLOSED,
    Connections,
)
from kohakuterrarium.api.remote_access.entrance.gate import EntranceGate
from kohakuterrarium.api.remote_access.ways.base import WayError
from kohakuterrarium.errors import NotFoundError
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.logging import get_logger

if TYPE_CHECKING:
    from kohakuterrarium.api.managers.keeper import Keeper
    from kohakuterrarium.api.remote_access.agents.signin.clients import Clients
    from kohakuterrarium.api.remote_access.agents.signin.provider import SignIn
    from kohakuterrarium.api.remote_access.agents.tools.extras import Extras
    from kohakuterrarium.api.remote_access.agents.tools.folders import Folders
    from kohakuterrarium.api.remote_access.agents.tools.manager import Managers
    from kohakuterrarium.api.remote_access.agents.tools.workshop import Workshop
    from kohakuterrarium.api.remote_access.opening import Opening

_PACKAGE = "kohakuterrarium.api.remote_access.agents"
make_clients = deferred(f"{_PACKAGE}.signin.clients:Clients")
make_sign_in = deferred(f"{_PACKAGE}.signin.provider:SignIn")
make_folders = deferred(f"{_PACKAGE}.tools.folders:Folders")
make_workshop = deferred(f"{_PACKAGE}.tools.workshop:Workshop")
make_extras = deferred(f"{_PACKAGE}.tools.extras:Extras")
make_managers = deferred(f"{_PACKAGE}.tools.manager:Managers")
load_settings = deferred("kohakuterrarium.computer.settings:load_settings")

logger = get_logger(__name__)

# How many of its last calls an agent's row can show.
_CALLS = 50
_LONGEST_NOTE = 160
# The argument that says best what a call was about.
_ABOUT = ("command", "code", "path", "pattern", "text", "to", "at", "job_id")


@dataclass(frozen=True)
class Call:
    """One use of a tool."""

    at: float
    tool: str
    about: str


def _about(args: dict[str, Any]) -> str:
    said = next((args[key] for key in _ABOUT if isinstance(args.get(key), str)), "")
    line = " ".join(said.split())
    return line if len(line) <= _LONGEST_NOTE else line[: _LONGEST_NOTE - 1] + "…"


class Agents(Audience):
    """The agents' side of the switch."""

    kind = "agents"

    def __init__(
        self,
        folder: Path,
        changed: Callable[[], None],
        keeper: "Callable[[], Keeper]",
    ) -> None:
        super().__init__(folder / "reopen-agents.json")
        self._changed = changed
        self.desk = AgentDesk(changed)
        self.store = AgentStore(folder / "agents.json")
        self.connections = Connections(changed, self.store.ids)
        self._keeper = keeper
        # By way: another address of the same way has another one.
        self._sign_ins: dict[str, "SignIn"] = {}
        self._calls: dict[str, deque[Call]] = defaultdict(lambda: deque(maxlen=_CALLS))
        self._writing: set[asyncio.Task[None]] = set()

    # Made at the first use, so that a server without agents starts without them.

    @cached_property
    def folders(self) -> "Folders":
        return make_folders()

    @cached_property
    def clients(self) -> "Clients":
        return make_clients(self.store.client)

    @cached_property
    def _managers(self) -> "Managers":
        return make_managers(self._keeper)

    @cached_property
    def _extras(self) -> "Extras":
        return make_extras(self.store.get, self._managers)

    @cached_property
    def workshop(self) -> "Workshop":
        """The tools that run while an address is open."""
        return make_workshop(self.folders, self._extras)

    # As an audience

    async def welcome(self, opening: "Opening", asked: bool) -> None:
        await self.workshop.start()
        if not asked:
            return
        if guest := opening.way.guest():
            name, key = guest
            await self._seat(name, key, opening.place)
        else:
            self.desk.expect()

    async def say_goodbye(self, opening: "Opening", code: int) -> bool:
        await self.connections.end_all(code, opening.origin)
        return False

    async def gone(self, opening: "Opening", place: str | None) -> None:
        await self.connections.end_all(ENTRANCE_CLOSED, opening.origin)
        self.desk.leave(opening.origin, last=not self.has_others(opening))
        if place is not None:
            await self.remove_place(place)

    async def closed(self, opening: "Opening") -> None:
        if self.has_others(opening):
            return
        self.desk.leave(None, last=True)
        if "workshop" in self.__dict__:
            await self.workshop.stop()

    # The door

    def door(
        self, gate: EntranceGate, way_id: str, is_on: Callable[[], bool]
    ) -> ASGIApp:
        """What an entrance serves: the agents' paths, and the gate behind them."""
        return AgentsDoor(gate, self, way_id, is_on)

    def sign_in_at(self, way_id: str, address: Address) -> "SignIn":
        """The sign-in of an address; one that is on its way survives a lost tunnel."""
        known = self._sign_ins.get(way_id)
        if known is None or known.origin != address.origin:
            known = self._sign_ins[way_id] = make_sign_in(
                address, self.desk, self.store, self.clients, self._changed
            )
        return known

    def note(self, agent: Agent, called: tuple[str, dict[str, Any]] | None) -> None:
        """An agent asked for something."""
        if called is not None:
            tool, args = called
            self._calls[agent.id].append(Call(time.time(), tool, _about(args)))
            self._changed()
        if self.store.note_use(agent):
            work = run_in_io_executor(self.store.keep_use, agent)
            task = asyncio.ensure_future(work)
            self._writing.add(task)
            task.add_done_callback(self._written)

    def _written(self, task: asyncio.Task[None]) -> None:
        self._writing.discard(task)
        if not task.cancelled() and task.exception() is not None:
            logger.warning("Last use not stored", error=str(task.exception()))

    async def _seat(self, name: str, key: str, place: str) -> None:
        """Give the only agent of an address its row, unless it has one."""
        if self.store.by_key(key, place) is None:
            await run_in_io_executor(partial(self.store.add_key, name, place, key=key))
            self._changed()

    # What the user does

    def _get(self, agent_id: str) -> Agent:
        agent = self.store.get(agent_id)
        if agent is None:
            raise NotFoundError("This agent is not in the list.")
        return agent

    async def add_key(self, name: str, way_id: str = "") -> str:
        """An address of its own for an agent that cannot sign in, by a way or by the one
        opened last; returns its id."""
        at = (o for o in self.open_now() if not o.way.guest())
        opening = next((o for o in at if way_id in ("", o.way.id)), None)
        if opening is None:
            raise WayError("not_open")
        name = " ".join(name.split())[:60] or "Agent"
        agent = await run_in_io_executor(self.store.add_key, name, opening.origin)
        self._changed()
        return agent.id

    def address_of(self, agent_id: str) -> str:
        """The whole address of an agent with a key."""
        agent = self._get(agent_id)
        if not agent.has_address:
            raise NotFoundError("This agent signs in and has no address of its own.")
        return f"{agent.place}{MCP_PATH}/{agent.key}"

    async def change(
        self,
        agent_id: str,
        *,
        screen: bool | None = None,
        manage: bool | None = None,
        user_id: int | None = None,
    ) -> None:
        """Give an agent a screen or the whole KT, or take it back."""
        agent = self._get(agent_id)
        if screen is not None and screen != agent.screen:
            await run_in_io_executor(self.store.change, agent_id, screen=screen)
            if not screen:
                await self._extras.stop_screen(agent_id)
        if manage is not None and manage != bool(agent.manager):
            if manage:
                manager = f"agent_{secrets.token_hex(6)}"
                values = {"manager": manager, "user_id": user_id}
                # It has its place before the list says that it manages.
                await self._managers.seat(replace(agent, **values))
            else:
                values = {"manager": "", "user_id": None}
                await self._managers.dismiss(agent)
            await run_in_io_executor(partial(self.store.change, agent_id, **values))
        self._changed()

    async def remove(self, agent_id: str) -> None:
        """Shut one agent out at once; the others stay."""
        self._get(agent_id)
        agent = await run_in_io_executor(self.store.remove, agent_id)
        if agent is not None:
            await self._forget(agent)
        self._changed()

    async def remove_place(self, place: str) -> None:
        """Forget the agents of an address that never comes back."""
        for agent in await run_in_io_executor(self.store.remove_place, place):
            await self._forget(agent)
        self._changed()

    async def _forget(self, agent: Agent) -> None:
        await self.connections.end(agent.id)
        self._calls.pop(agent.id, None)
        for end, whose in (
            (self.workshop.end_agent, agent.id),
            (self._extras.forget, agent),
        ):
            try:
                await end(whose)
            except Exception as exc:  # noqa: BLE001 - it is shut out all the same
                logger.warning("Not all of an agent was removed", error=str(exc))

    async def add_folder(self, path: str) -> None:
        await run_in_io_executor(self.folders.add, path)
        self._changed()

    async def remove_folder(self, name: str) -> None:
        await self.workshop.remove_folder(name)
        self._changed()

    # What the pages show

    def status(self) -> dict[str, Any]:
        """The addresses, who waits, who is in, and where they start."""
        is_open = self.state == "open"
        here = {opening.place: way for way, opening in self.openings.items()}
        main = self.main
        return {
            "state": self.state,
            "way": self.way,
            "address": self._address(main) if main else None,
            "reason": self.reason,
            "reason_detail": self.detail,
            "openings": self.rows(),
            "seconds_expected": self.desk.seconds_expected() if is_open else 0,
            "requests": [
                {
                    "id": knock.id,
                    "number": knock.number,
                    "name": knock.name,
                    "host": knock.host,
                }
                for knock in self.desk.waiting()
            ],
            "agents": [self._row(agent, here) for agent in self.store.all()],
            "folders": self.folders.rows(),
            "has_screen": bool(load_settings().places),
        }

    def rows(self) -> list[dict[str, Any]]:
        """The addresses as an agent needs them."""
        rows = super().rows()
        for row in rows:
            if row["address"]:
                row["address"] = self._address(self.openings[row["way"]])
        return rows

    @staticmethod
    def _address(opening: "Opening") -> str | None:
        """What an agent is given; OpenAI's tunnel has an ID instead of an address."""
        if opening.way.guest():
            return opening.place
        return f"{opening.origin}{MCP_PATH}" if opening.origin else None

    def _row(self, agent: Agent, here: dict[str | None, str]) -> dict[str, Any]:
        calls = self._calls.get(agent.id, ())
        return {
            "id": agent.id,
            "name": agent.name,
            "host": agent.host,
            "place": agent.place,
            "is_here": agent.place in here,
            # By which open way it comes.
            "way": here.get(agent.place),
            "has_key": agent.has_address,
            "added_at": agent.added_at,
            "used_at": agent.used_at,
            "screen": agent.screen,
            "manages": bool(agent.manager),
            "calls": [
                {"at": call.at, "tool": call.tool, "about": call.about}
                for call in reversed(calls)
            ],
        }


__all__ = ["Agents"]
