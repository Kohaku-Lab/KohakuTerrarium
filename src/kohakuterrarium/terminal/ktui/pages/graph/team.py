"""Who is on which channel, and who messages whom without one, read from the engine's graph."""

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

import kohakuterrarium.terminal.ktui.frame.data as data
from kohakuterrarium.core.config.attention import without_time
from kohakuterrarium.terminal.ktui.channels import open_channels

if TYPE_CHECKING:
    from kohakuterrarium.terminal.ktui.shell.shell import KtuiShell

SEND, LISTEN = "send", "listen"
CHANNEL, DIRECT = "channel:", "direct:"


@dataclass(frozen=True)
class Spot:
    """Where the Graph page is: on a cell, on a row's name (``column`` None) or on a creature
    (``row`` None). ``row``: ``channel:<name>`` or ``direct:<creature>``; ``column``: a creature.
    """

    row: str | None = None
    column: str | None = None

    @property
    def channel(self) -> str | None:
        kind, _, name = (self.row or "").partition(":")
        return name if kind + ":" == CHANNEL else None

    @property
    def direct(self) -> str | None:
        """The creature whose direct reach the row shows."""
        kind, _, cid = (self.row or "").partition(":")
        return cid if kind + ":" == DIRECT else None


@dataclass(frozen=True)
class Team:
    """One graph as the page shows it. Creatures go by their id."""

    # creature → name, in the rail's order; channel → what it is for
    names: dict[str, str] = field(default_factory=dict)
    channels: dict[str, str] = field(default_factory=dict)
    # creature → channels
    sends: dict[str, frozenset[str]] = field(default_factory=dict)
    listens: dict[str, frozenset[str]] = field(default_factory=dict)
    # creature → those it can message without a channel; they can answer the same way
    reach: dict[str, tuple[str, ...]] = field(default_factory=dict)
    # creature → the one that created it
    parents: dict[str, str] = field(default_factory=dict)
    # channel → the creature that created it; channels others may not add members to
    creators: dict[str, str] = field(default_factory=dict)
    closed: frozenset[str] = frozenset()
    # channel → who reads its messages at once, where something of its own is said of it
    reading: dict[str, dict[str, Any]] = field(default_factory=dict)

    @property
    def rows(self) -> list[str]:
        return [CHANNEL + c for c in self.channels] + [DIRECT + c for c in self.reach]

    @property
    def columns(self) -> list[str]:
        return list(self.names)

    def does(self, cid: str, direction: str, channel: str) -> bool:
        table = self.sends if direction == SEND else self.listens
        return channel in table.get(cid, ())

    def on(self, channel: str, direction: str) -> list[str]:
        """The names of those who send, or listen."""
        return [n for c, n in self.names.items() if self.does(c, direction, channel)]

    def children(self, cid: str) -> list[str]:
        return [c for c in self.names if self.parents.get(c) == cid]

    def below(self, cid: str) -> list[str]:
        """What it created, what those created, and so on."""
        found, nearest = [], [cid]
        while nearest:
            seen = {cid, *found}
            nearest = [
                c
                for c in self.names
                if self.parents.get(c) in nearest and c not in seen
            ]
            found += nearest
        return found

    def has(self, spot: Spot) -> bool:
        return (
            spot != Spot()
            and (spot.row is None or spot.row in self.rows)
            and (spot.column is None or spot.column in self.names)
        )

    def step(self, spot: Spot, down: int, right: int) -> Spot:
        """``spot`` moved by rows and columns, over the names too; the same at an edge."""
        row = _step([None, *self.rows], spot.row, down)
        column = _step([None, *self.columns], spot.column, right)
        found = Spot(row, column)
        return found if self.has(found) else spot

    def nearest(self, spot: Spot, before: "Team") -> Spot:
        """``spot``, or what took its place since the graph was ``before``."""
        row = _nearest(spot.row, before.rows, self.rows)
        column = _nearest(spot.column, before.columns, self.columns)
        found = Spot(row, column)
        return found if found != Spot() else Spot(None, next(iter(self.names), None))


def _step(values: list[str | None], value: str | None, by: int) -> str | None:
    at = values.index(value) if value in values else 0
    return values[max(0, min(at + by, len(values) - 1))]


def _nearest(value: str | None, before: list[str], now: list[str]) -> str | None:
    if value is None or value in now or not now:
        return value if value in now else None
    index = before.index(value) if value in before else 0
    return now[min(index, len(now) - 1)]


def read(shell: "KtuiShell") -> Team:
    """The focused creature's graph."""
    graph = data.graph_of(shell)
    if graph is None:
        return Team()
    entries = {c: e for c, e in shell.entries.items() if c in graph.creature_ids}
    known = open_channels(graph)

    def edges(table: dict) -> dict[str, frozenset[str]]:
        return {c: frozenset(table.get(c, ())) & frozenset(known) for c in entries}

    reach = {}
    for cid, entry in entries.items():
        if getattr(entry.creature, "is_privileged", False):
            to = tuple(c for c in entries if c != cid)
        else:
            to = tuple(c for c in entries if graph.parent_links.get(c) == cid)
        if to:
            reach[cid] = to
    links = {c: p for c, p in graph.parent_links.items() if p in entries}
    return Team(
        names={cid: e.view.name for cid, e in entries.items()},
        channels={c: graph.channels[c].description or "" for c in known},
        sends=edges(graph.send_edges),
        listens=edges(graph.listen_edges),
        reach=reach,
        parents={c: links[c] for c in entries if c in links},
        creators={c: who for c in known if (who := graph.channels[c].creator)},
        closed=frozenset(c for c in known if graph.channels[c].closed),
        reading={
            c: said
            for c in known
            if (said := without_time(graph.channels[c].attention))
        },
    )
