"""Changes to the focused graph: who sends and listens where, channels and creatures. They run
one after another; what can be reversed is on the undo list.
"""

import asyncio
from collections.abc import Awaitable, Callable, Coroutine, Iterable
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from kohakutui.ui import Confirm, Picker

import kohakuterrarium.terminal.ktui.frame.data as data
from kohakuterrarium.core.config.attention import said_of
from kohakuterrarium.terminal.ktui.format import reason_line
from kohakuterrarium.terminal.ktui.pages.graph import adding
from kohakuterrarium.terminal.ktui.pages.graph import attention
from kohakuterrarium.terminal.ktui.pages.graph import growth
from kohakuterrarium.terminal.ktui.pages.graph.team import LISTEN, SEND, Team, read
from kohakuterrarium.terminal.ktui.remote.absence import absence_of
from kohakuterrarium.terminal.ktui.remote.errors import Unanswered
from kohakuterrarium.terminal.ktui.settings.kept import ATTENTION
from kohakuterrarium.terminal.ktui.words import reason_of, say
from kohakuterrarium.terrarium.service.service import LocalTerrariumService
from kohakuterrarium.utils.logging import get_logger

if TYPE_CHECKING:
    from kohakuterrarium.terminal.ktui.shell.shell import KtuiShell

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


Ask = Callable[["KtuiShell"], Awaitable[adding.Wanted | None]]
OPEN, CLOSED = "open", "closed"
# the channel for a graph that has none
TEAM = "team"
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
                        why=reason_line(reason_of(exc)),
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
        others = [
            one
            for one in graph.creature_ids
            if one != cid
            and any(
                channel in edges.get(one, ())
                for edges in (graph.send_edges, graph.listen_edges)
            )
        ]
        name = self.shell.entries[cid].view.name
        await self._wire(cid, channel, direction, on)
        text = say(SAID[direction, on], name=name, channel=channel)
        self._made(text, lambda: self._wire(cid, channel, direction, not on, others))

    async def _wire(
        self,
        cid: str,
        channel: str,
        direction: str,
        on: bool,
        others: Iterable[str] = (),
    ) -> None:
        """``others`` are on the channel: a creature that lives in another session than
        they do now joins theirs with it."""
        engine = self.shell.engine
        if not hasattr(engine, "wire_creature"):
            engine = LocalTerrariumService(engine)
        entry, graph_id = self.shell.entries.get(cid), self._graph_with(cid)
        if graph_id is None:
            raise Refused(say("that creature is gone"))
        if entry and (away := absence_of(entry.creature)) is not None:
            raise Refused(
                say(
                    "{name} can be changed once {machine} is back",
                    name=entry.view.name,
                    machine=away.machine,
                )
            )
        found = [one for one in map(self._graph_with, others) if one is not None]
        if on and found and graph_id not in found:
            await engine.wire_creature(found[0], cid, channel, direction, join=True)
        else:
            await engine.wire_creature(graph_id, cid, channel, direction, enabled=on)

    def _graph_with(self, cid: str) -> str | None:
        """The graph a creature is in, also one that left an attached session."""
        if (entry := self.shell.entries.get(cid)) is not None:
            return entry.creature.graph_id
        there = self.shell.splits.moved.get(cid)
        return there.session_id if there else None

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
        """What it is for, whether every creature may add members to it, and who reads a
        message at once."""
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
        rule = info.attention or {}
        reading = attention.fields(rule, attention.general(self._told_attention()))
        title = say("Channel #{name}", name=name)
        values = await self.shell.forms.ask(title, [*fields, *reading])
        if values is None:
            return
        changed = [k for k in before if values[k].strip() != before[k]]
        read = attention.changed(reading, values)
        if not changed and not read:
            return

        async def put(to: dict[str, str], how: dict[str, Any]) -> None:
            new: dict[str, Any] = {k: to[k].strip() for k in changed}
            if "closed" in new:
                new["closed"] = new["closed"] == CLOSED
            if how:
                new["attention"] = how
            await engine.update_channel(graph.graph_id, name, **new)

        await put(values, read)
        back = {field: rule.get(field) for field in read}
        self._made(say("#{name} is changed", name=name), lambda: put(before, back))

    def _told_attention(self) -> dict[str, Any]:
        return self.shell.kept.now(ATTENTION)

    async def edit_listener(self, cid: str, channel: str) -> None:
        """When one creature reads this channel, where not as the others do."""
        engine, graph = self.shell.engine, self._graph
        block = graph.channels[channel].attention or {}
        names = (cid, self.shell.entries[cid].view.name)
        rule, name = said_of(block, names), names[1]
        held = {k: v for k, v in block.items() if k != "members"}
        above = {**attention.general(self._told_attention()), **held}
        fields = attention.fields(rule, above)
        title = say("{name} in #{channel}", name=name, channel=channel)
        values = await self.shell.forms.ask(title, fields)
        read = attention.changed(fields, values) if values else {}
        if not read:
            return

        async def put(how: dict[str, Any]) -> None:
            new = {"members": {cid: how}}
            await engine.update_channel(graph.graph_id, channel, attention=new)

        await put(read)
        back = {field: rule.get(field) for field in read}
        self._made(
            say("{name} reads #{channel} otherwise", name=name, channel=channel),
            lambda: put(back),
        )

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

    async def add_creature(self, ask: Ask = adding.ask) -> str:
        """Adds what ``ask`` learned from the user; its name, empty when they left."""
        shell = self.shell
        if (wanted := await ask(shell)) is None:
            return ""
        channel = await self._way_in() if wanted.machine else ""
        name = await adding.start(shell, wanted, self._graph.graph_id, channel)
        shell.app.notify(say("added {name}", name=name), "success")
        return name

    async def _way_in(self) -> str:
        """The channel by which a creature of another machine joins: the first one of the
        graph, else a new one for everybody."""
        open_ones = [
            name
            for name, info in self._graph.channels.items()
            if not getattr(info, "direct", False)
        ]
        if not open_ones:
            await self.add_channel(TEAM)
        return open_ones[0] if open_ones else TEAM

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
        said = say("{name} will not be stopped") if waited else say("{name} runs again")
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

    async def choose_removed(self) -> None:
        """Asks which creature is removed."""
        shell = self.shell
        if len(shell.entries) < 2:
            raise Refused(say("the last creature stays (/exit leaves)"))
        items = [
            {"value": cid, "label": entry.view.name}
            for cid, entry in shell.entries.items()
        ]
        picker = Picker(items=items, title=say("Remove a creature"))
        if cid := await shell.panel(picker):
            await self.remove_creature(str(cid), read(shell))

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
                self._tell_copies([cid])
            return
        choices = _removals(name, team, cid, len(below) + 1 < len(shell.entries))
        answer = await shell.panel(Picker(items=choices, title=question))
        if answer not in (ONLY, SUBTREE):
            return
        waiting = await shell.engine.remove_creature(cid, subtree=answer == SUBTREE)
        gone = below if answer == SUBTREE else []
        shell.app.notify(_removed(name, len(gone), waiting), "success")
        self._tell_copies([cid, *gone])

    def _tell_copies(self, removed: list[str]) -> None:
        """Say where the work is that buds which were removed left in their copies."""
        for one in self.shell.engine.copies_left(removed):
            said = say(
                "What {name} changed is not all in the project. It stays in {folder}, "
                "on the branch {branch}.",
                **one,
            )
            self.shell.app.notify(said, "warning")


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
