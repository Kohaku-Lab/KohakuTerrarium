"""Changes to the focused graph: who sends and listens where, channels and creatures. They run
one after another; what can be reversed is on the undo list.
"""

import asyncio
from collections.abc import Awaitable, Callable, Coroutine
from dataclasses import dataclass
from collections.abc import Iterable
from typing import TYPE_CHECKING, Any

from kohakutui.ui import Confirm, Picker, Prompt

import kohakuterrarium.builtins.ktui.frame.data as data
from kohakuterrarium.builtins.ktui.absence import absence_of
from kohakuterrarium.builtins.ktui.format import one_line, reason_line
from kohakuterrarium.builtins.ktui.pages.graph import growth
from kohakuterrarium.builtins.ktui.pages.graph.team import LISTEN, SEND, Team
from kohakuterrarium.builtins.ktui.remote_errors import Unanswered
from kohakuterrarium.builtins.ktui.words import said_by_server, say
from kohakuterrarium.studio.catalog.packages.scan import scan_catalog
from kohakuterrarium.studio.sessions.module_defaults import asking_first
from kohakuterrarium.terrarium.service.service import LocalTerrariumService
from kohakuterrarium.utils.logging import get_logger

if TYPE_CHECKING:
    from kohakuterrarium.builtins.ktui.shell import KtuiShell

logger = get_logger(__name__)

SAID = {
    (SEND, True): "{name} now sends to #{channel}",
    (SEND, False): "{name} no longer sends to #{channel}",
    (LISTEN, True): "{name} now listens to #{channel}",
    (LISTEN, False): "{name} no longer listens to #{channel}",
}


@dataclass(frozen=True)
class Change:
    """One change made here: what was said about it, and the call that reverses it."""

    text: str
    reverse: Callable[[], Awaitable[Any]]


OPEN, CLOSED = "open", "closed"
# the answers to removing a creature that created others
NOT, ONLY, SUBTREE = "not", "only", "subtree"


class Refused(Exception):
    """A change that is not made, with the reason for the user."""


class GraphEdit:
    def __init__(self, shell: "KtuiShell"):
        self.shell = shell
        self.changes: list[Change] = []
        self._one_at_a_time = asyncio.Lock()

    def start(self, change: Coroutine) -> None:
        self.shell.spawn(self._run(change))

    async def _run(self, change: Coroutine) -> None:
        notify = self.shell.app.notify
        async with self._one_at_a_time:
            try:
                await change
            except Refused as exc:
                notify(str(exc), "info")
            except Unanswered as exc:
                notify(str(exc), "warning")
            except Exception as exc:
                logger.warning("graph edit failed", error=str(exc))
                notify(
                    say(
                        "not changed: {why}",
                        why=reason_line(said_by_server(str(exc))),
                    ),
                    "error",
                )
        self.shell.sync_creatures()

    @property
    def _graph(self) -> Any:
        graph = data.graph_of(self.shell)
        if graph is None:
            raise Refused(say("the graph is gone"))
        return graph

    # -- who is on a channel --------------------------------------------

    async def toggle(self, cid: str, channel: str, direction: str) -> None:
        """``cid`` starts or stops sending (or listening) on ``channel``."""
        graph = self._graph
        table = graph.send_edges if direction == SEND else graph.listen_edges
        on = channel not in table.get(cid, ())
        await self._wire(cid, channel, direction, on)
        name = self.shell.entries[cid].view.name
        text = say(SAID[direction, on], name=name, channel=channel)
        self._made(text, lambda: self._wire(cid, channel, direction, not on))

    async def _wire(self, cid: str, channel: str, direction: str, on: bool) -> None:
        engine = self.shell.engine
        if not hasattr(engine, "wire_creature"):
            engine = LocalTerrariumService(engine)
        entry = self.shell.entries.get(cid)
        if entry is None:
            raise Refused(say("that creature is gone"))
        if (away := absence_of(entry.creature)) is not None:
            raise Refused(
                say(
                    "{name} can be changed once {machine} is back",
                    name=entry.view.name,
                    machine=away.machine,
                )
            )
        graph_id = entry.creature.graph_id
        await engine.wire_creature(graph_id, cid, channel, direction, enabled=on)

    def _made(self, text: str, reverse: Callable[[], Awaitable[Any]]) -> None:
        self.changes.append(Change(text, reverse))
        self.shell.app.notify(text, "success")

    async def undo(self) -> None:
        if not self.changes:
            return
        change = self.changes.pop()
        await change.reverse()
        self.shell.app.notify(say("undone: {text}", text=change.text), "info")

    # -- channels -------------------------------------------------------

    async def add_channel(self, name: str) -> None:
        """A channel on which every creature that is there sends and listens."""
        graph = self._graph
        graph_id, entries = graph.graph_id, self.shell.entries
        members = [entries[cid] for cid in graph.creature_ids if cid in entries]
        await self.shell.engine.add_channel(graph_id, name, "")
        text = say("#{name} is ready", name=name)
        self.changes.append(Change(text, lambda: self._take_back(graph_id, name)))
        missing = []
        for entry in sorted(members, key=lambda e: e.view.name):
            if absence_of(entry.creature) is not None:
                missing.append(entry.view.name)
                continue
            for direction in (SEND, LISTEN):
                await self._wire(entry.creature.creature_id, name, direction, True)
        if missing:
            text = say(
                "#{name} is ready, without {missing}: not connected now",
                name=name,
                missing=", ".join(missing),
            )
        self.shell.app.notify(text, "success")

    async def _take_back(self, graph_id: str, name: str) -> None:
        channel = self.shell.engine.channel(graph_id, name)
        if getattr(channel, "history", None):
            raise Refused(
                say("#{name} has messages: x on its name removes it", name=name)
            )
        await self.shell.engine.remove_channel(graph_id, name)

    async def edit_channel(self, name: str) -> None:
        """What it is for, and whether every creature may add members to it."""
        engine, graph = self.shell.engine, self._graph
        info = graph.channels[name]
        before = {
            "description": (info.description or "").strip(),
            "closed": CLOSED if info.closed else OPEN,
        }
        fields = [
            {
                "name": "description",
                "label": say("For"),
                "value": before["description"],
                "hint": say("what the channel is for; creatures read it"),
            },
            {
                "name": "closed",
                "label": say("Members"),
                "value": before["closed"],
                "control": "select",
                "options": [
                    {"label": say("open to all"), "value": OPEN},
                    {"label": say("closed"), "value": CLOSED},
                ],
                "hint": say(
                    "closed: only its creator's team and privileged creatures add members"
                ),
            },
        ]
        values = await self.shell.forms.ask(say("Channel #{name}", name=name), fields)
        changed = [k for k in before if values and values[k].strip() != before[k]]
        if not changed:
            return

        async def put(to: dict[str, str]) -> None:
            new: dict[str, Any] = {k: to[k].strip() for k in changed}
            if "closed" in new:
                new["closed"] = new["closed"] == CLOSED
            await engine.update_channel(graph.graph_id, name, **new)

        await put(values)
        self._made(say("#{name} is changed", name=name), lambda: put(before))

    async def remove_channel(self, name: str, members: str) -> None:
        """``members``: who is on it, for the question."""
        shell, graph_id = self.shell, self._graph.graph_id
        question = say(
            "Remove #{name}? On it: {members}. This cannot be undone.",
            name=name,
            members=members,
        )
        if await shell.panel(Confirm(question=question)):
            await shell.engine.remove_channel(graph_id, name)
            shell.app.notify(say("#{name} is removed", name=name), "success")

    # -- creatures ------------------------------------------------------

    async def add_creature(self) -> None:
        shell, graph_id = self.shell, self._graph.graph_id
        config = await self._pick_config()
        if not config:
            return
        name = await shell.panel(
            Prompt(question=say("Name (empty: the config's)"), placeholder="")
        )
        if name is None:
            return
        # A KT that this terminal only joined gives it the settings itself.
        joined = getattr(shell.engine, "keeps_running", False)
        creature = await shell.engine.add_creature(
            config,
            graph=graph_id,
            io="hosted",
            name=str(name).strip() or None,
            **({} if joined else {"settings": asking_first()}),
        )
        shell.app.notify(say("added {name}", name=creature.name), "success")

    async def _pick_config(self) -> str:
        """An installed creature, or a path that is typed."""
        shell = self.shell
        try:
            entries = [e for e in scan_catalog() if e.type == "creature"]
        except Exception as exc:
            logger.warning("installed creatures not listed", error=str(exc))
            entries = []
        items = [
            {
                "label": e.name,
                "detail": one_line(e.description or str(e.path), 60),
                "value": str(e.path),
                "group": e.source or say("installed"),
            }
            for e in entries
        ]
        items.append(
            {"label": say("a config path…"), "value": "path:", "group": say("other")}
        )
        picked = await shell.panel(
            Picker(
                items=items,
                title=say("Add a creature"),
                placeholder=say("type to filter installed creatures"),
                sidebar=True,
                max_visible=10,
            )
        )
        if picked != "path:":
            return str(picked or "")
        typed = Prompt(
            question=say("Creature config path"), placeholder="./creatures/x"
        )
        return str(await shell.panel(typed) or "").strip()

    async def stop_creature(self, cid: str) -> None:
        """Asks first while it works."""
        shell, entry = self.shell, self.shell.entries[cid]
        name = entry.view.name
        question = say("{name} is working. Stop it and what it runs?", name=name)
        working = shell.is_busy(entry) and absence_of(entry.creature) is None
        if working and not await shell.panel(Confirm(question=question)):
            return
        later = _later(
            say("Still to be stopped: {places}."), await shell.engine.stop(cid) or ()
        )
        shell.app.notify(later or say("{name} is stopped", name=name), "success")

    async def start_creature(self, cid: str) -> None:
        entry = self.shell.entries[cid]
        waited = absence_of(entry.creature) is not None
        await self.shell.engine.start(cid)
        said = (
            say("{name} is not stopped any more")
            if waited
            else say("{name} runs again")
        )
        self.shell.app.notify(say(said, name=entry.view.name), "success")

    async def limit_creature(self, cid: str, team: Team) -> None:
        """How far its team may grow."""
        shell, entry = self.shell, self.shell.entries[cid]
        now = growth.growth(entry.creature)
        fields = growth.fields(now, len(team.below(cid)))
        values = await shell.forms.ask(
            say("What {name} may spawn", name=entry.view.name), fields
        )
        limits = growth.changed(fields, values) if values else {}
        if limits:
            await shell.engine.set_spawn_budget(cid, **limits)
            shell.app.notify(
                say("{name}: limits changed", name=entry.view.name), "success"
            )

    async def remove_creature(self, cid: str, team: Team) -> None:
        """One that created others: they stay, or they go with it."""
        shell = self.shell
        if len(shell.entries) < 2:
            raise Refused(say("the last creature stays (/exit leaves)"))
        name = shell.entries[cid].view.name
        question = say(
            "Remove {name}? Its session stays saved. This cannot be undone.", name=name
        )
        below = team.below(cid)
        if not below:
            if await shell.panel(Confirm(question=question)):
                waiting = await shell.engine.remove_creature(cid)
                shell.app.notify(_removed(name, 0, waiting), "success")
            return
        choices = _removals(name, team, cid, len(below) + 1 < len(shell.entries))
        answer = await shell.panel(Picker(items=choices, title=question))
        if answer not in (ONLY, SUBTREE):
            return
        waiting = await shell.engine.remove_creature(cid, subtree=answer == SUBTREE)
        gone = len(below) if answer == SUBTREE else 0
        shell.app.notify(_removed(name, gone, waiting), "success")


def _removed(name: str, below: int, waiting: Any) -> str:
    said = (
        say("removed {name} and {below} below it") if below else say("removed {name}")
    )
    later = _later(say("Still to be removed: {places}."), waiting or ())
    return ". ".join(p for p in (say(said, name=name, below=below), later) if p)


def _later(said: str, waiting: Iterable[dict[str, str]]) -> str:
    """``said`` of what happens once its machine is back; empty when nothing waits."""
    places: dict[str, list[str]] = {}
    for one in waiting:
        places.setdefault(one["machine"], []).append(one["name"])
    found = [
        say(
            "{names} on {machine}, as soon as that machine is back",
            names=", ".join(names),
            machine=repr(machine),
        )
        for machine, names in places.items()
    ]
    return say(said, places="; ".join(found)) if found else ""


def _removals(name: str, team: Team, cid: str, all_may_go: bool) -> list[dict]:
    """The answers for a creature that created others, the declining one first."""
    children, below = team.children(cid), team.below(cid)
    heir = team.names.get(team.parents.get(cid, ""))
    kept = say("remove it, keep what it created ({n})")
    if heir:
        kept += "; {heir} takes it over"
    items = [
        {"label": say("do not remove {name}", name=name), "value": NOT},
        {
            "label": say(kept, n=len(children), heir=heir),
            "detail": ", ".join(team.names[c] for c in children),
            "value": ONLY,
        },
    ]
    if all_may_go:
        items.append(
            {
                "label": say("remove everything below it too ({n})", n=len(below)),
                "detail": ", ".join(team.names[c] for c in below),
                "value": SUBTREE,
            }
        )
    return items
