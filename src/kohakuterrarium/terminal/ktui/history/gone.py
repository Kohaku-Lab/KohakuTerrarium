"""The creatures that are not in the session any more: what each used, and its conversation."""

import asyncio
from collections.abc import Mapping
from functools import partial
from typing import TYPE_CHECKING, Any

from kohakutui.ui import Node, Scroll

from kohakuterrarium.llm.cost import add_cost, cost_fields, no_cost
from kohakuterrarium.studio.persistence.viewer.summary import build_subagent_usage
from kohakuterrarium.terminal.ktui.board import trace_height
from kohakuterrarium.terminal.ktui.history.replay import draw
from kohakuterrarium.terminal.ktui.history.spent import Usage
from kohakuterrarium.terminal.ktui.history.turns import (
    RESUME_TURNS,
    Part,
    part_of,
    read_part,
)
from kohakuterrarium.terminal.ktui.remote.history import RemoteHistory
from kohakuterrarium.terminal.ktui.view.transcript import Transcript
from kohakuterrarium.terminal.ktui.view.view import CreatureView
from kohakuterrarium.terminal.ktui.words import say
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.network.address import named

if TYPE_CHECKING:
    from kohakuterrarium.terminal.ktui.shell.shell import KtuiShell

logger = get_logger(__name__)


class Gone:
    """The figures of each creature that left, by its name; its sub-agents are in the cost."""

    def __init__(self, shell: "KtuiShell"):
        self.shell = shell
        self._used: dict[str, Usage] = {}
        # what each is called in the record, where that is another name
        self._recorded_as: dict[str, str] = {}

    def names(self) -> list[str]:
        """Those that left and whose names none of the creatures here has."""
        here = {entry.view.name for entry in self.shell.entries.values()}
        return [
            name for name in {**self._recorded_as, **self._used} if name not in here
        ]

    def not_here(self) -> dict[str, Usage]:
        """What each of them used, without those that used nothing."""
        used = {name: self._used[name] for name in self.names() if name in self._used}
        return {name: u for name, u in used.items() if u.tokens_in or u.tokens_out}

    def left(self, view: CreatureView, recorded_as: str) -> None:
        """Keep what a creature used whose view goes away now."""
        self._recorded_as[view.name] = recorded_as
        if not (view.usage.tokens_in or view.usage.tokens_out):
            # it worked before ktui was there
            self.shell.spawn(self.recall())
            return
        self._used[view.name] = _together(
            view.usage.model,
            (view.usage.tokens_in, view.usage.tokens_out, view.usage.cached),
            view.usage.whole_cost(),
        )

    async def recall(self) -> None:
        """Read from the record of the session who left it before ktui was there."""
        try:
            for one in reversed(await self._recorded()):
                self._used.setdefault(self._name_of(one), _of_record(one))
        except Exception as e:
            logger.debug("creatures that left could not be read", error=str(e))

    def _name_of(self, one: Mapping[str, Any]) -> str:
        """What to call one of the record, the newest first: one that worked on another
        machine is recorded apart, and others may have had its name before it."""
        shown = one.get("shown") or one["name"]
        if shown == one["name"]:
            return shown
        name, number = shown, 1
        here = {entry.view.name for entry in self.shell.entries.values()}
        known = self._recorded_as
        while name in here or known.get(name, shown) not in (shown, one["name"]):
            number += 1
            name = f"{shown} ({number})"
        known[name] = one["name"]
        return name

    async def read(self, name: str) -> None:
        """Show the conversation of one that left over the input; esc closes it."""
        shell = self.shell
        problem = ""
        try:
            part = await self._part(self._recorded_as.get(name, name))
        except Exception as e:
            part = None
            problem = say("history of {name} not read: {why}", name=name, why=e)
        if part is None:
            problem = problem or say(
                "this session keeps no record of {name}", name=name
            )
            shell.app.notify(problem, "warning")
            return
        # there is nothing to open further back
        part.older, part.unread = 0, False

        def opened(node: Node) -> None:
            view = CreatureView(
                shell.app,
                "",
                name,
                **shell.config.calls,
                focused=False,
                row=shell.chrome.live,
                doc=Transcript(shell.app, node.id, node.kind),
                columns=shell.chat_columns,
            )
            with shell.app.batch():
                draw(view, part)

        title = say("{name} left", name=name)
        await shell.panel(Scroll(title=title, height=trace_height()), on_open=opened)

    async def _part(self, name: str) -> Part | None:
        """The last turns of the creature recorded as ``name``; None without a record."""
        engine = self.shell.engine
        if getattr(engine, "keeps_running", False):
            session, held = engine.session, RemoteHistory()
            path = f"/api/sessions/{named(session.session_id)}/history/{named(name)}"

            async def ask(before: str | None) -> dict:
                where = {"before": before} if before else {}
                return await session.get(path, **where) or {}

            await held.read(ask)
            return part_of(held.events, held.branches, turns=RESUME_TURNS)
        store = getattr(self.shell.focused.agent, "session_store", None)
        if store is None:
            return None
        part = await store.run(partial(read_part, store, name, turns=RESUME_TURNS))
        return part or part_of(store.get_events(name), turns=RESUME_TURNS)

    async def _recorded(self) -> list[dict[str, Any]]:
        engine = self.shell.engine
        if getattr(engine, "keeps_running", False):
            session = engine.session
            path = f"/api/sessions/{named(session.session_id)}/summary"
            return (await session.get(path, only="subagents") or {}).get("left") or []
        store = getattr(self.shell.focused.agent, "session_store", None)
        if store is None:
            return []
        return (await asyncio.to_thread(build_subagent_usage, store, ""))["left"]


def _of_record(one: Mapping[str, Any]) -> Usage:
    cost = no_cost()
    for part in (one, one.get("subagents") or {}):
        add_cost(cost, cost_fields(part) or no_cost())
    tokens = one.get("tokens") or {}
    counted = (tokens.get(kind) or 0 for kind in ("prompt", "completion", "cached"))
    return _together("", tuple(counted), cost)


def _together(model: str, counted: tuple[int, ...], cost: dict[str, float]) -> Usage:
    into, out, cached = counted
    return Usage(model=model, tokens_in=into, tokens_out=out, cached=cached, cost=cost)
