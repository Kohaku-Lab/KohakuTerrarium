"""What the node process of this computer runs, known here without asking it.

The node sends the graphs that changed before it answers the request that changed
them, so a caller finds what it just did.
"""

import pickle
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field, replace
from functools import cached_property, partial
from pathlib import Path
from typing import Any

from kohakuterrarium.terrarium.graph.topology import GraphTopology, note_ended
from kohakuterrarium.terrarium.service.dto import CreatureInfo
from kohakuterrarium.terrarium.service.wire import (
    unpack_creature_info,
    unpack_graph_topology,
)
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


@dataclass(frozen=True)
class KnownGraph:
    """One graph of the node; ``facts`` is what Studio told of its session."""

    topology: GraphTopology
    creatures: dict[str, CreatureInfo]
    facts: Mapping[str, Any]

    @cached_property
    def _packed_session(self) -> bytes:
        return pickle.dumps(dict(self.facts["session"]))

    def session(self) -> dict[str, Any]:
        """The handle of its session, as a copy of the caller's own."""
        return pickle.loads(self._packed_session)


def _never() -> bool:
    return False


def rested(turn: Mapping[str, Any] | None) -> dict[str, Any] | None:
    """What is still true of a turn once its process has ended.

    One that was over stays so; nobody is at work any more, and which questions are
    open is told by the session files.
    """
    if turn is None or turn.get("state") in ("running", "waiting"):
        return None
    return {**turn, "ask": None, "questions": []}


@dataclass
class OwnDirectory:
    """The graphs of the node, as it reported them last.

    Until the process that runs now has reported (``is_current``), its creatures are
    shown at rest. ``graphs`` is never changed but replaced, so that a thread that reads
    it has those of one report.
    """

    graphs: dict[str, KnownGraph] = field(default_factory=dict)
    # What Studio told of the node itself.
    about: Mapping[str, Any] = field(default_factory=dict)
    # The node has ended until somebody needs it, and brings all of this back then.
    asleep: bool = False
    # Another number once anything may have changed there, also what is not in here.
    stirs: int = 0
    # Whether the process that runs now said this, and not the one before it.
    is_current: bool = False
    # Whether that process is there and nothing was heard of it lately.
    is_silent: Callable[[], bool] = _never
    # A graph that ended -> the one its creatures were in after that.
    went_on: dict[str, str] = field(default_factory=dict)
    # Called after a report, with the ids of the graphs that changed or went.
    on_change: list[Callable[[set[str]], None]] = field(default_factory=list)
    # Called when the node has told everything it runs, after each of its starts.
    on_start: list[Callable[[], None]] = field(default_factory=list)

    @property
    def is_held_up(self) -> bool:
        """Whether the node answers nothing now: it is silent, or starts again."""
        return self.is_silent() or not (self.is_current or self.asleep)

    def take(self, report: Mapping[str, Any]) -> None:
        """Take in a report; a ``full`` one names every graph there is."""
        packed: dict[str, Any] = report["graphs"]
        self.about = report["about"]
        self.stirs = report["stirs"]
        changed = set(packed)
        before = {one.creature_id: one.graph_id for one in self.creatures()}
        if report.get("full"):
            changed |= set(self.graphs)
        graphs = {} if report.get("full") else dict(self.graphs)
        for graph_id, one in packed.items():
            if one is None:
                graphs.pop(graph_id, None)
                continue
            infos = [unpack_creature_info(info) for info in one["creatures"]]
            graphs[graph_id] = KnownGraph(
                unpack_graph_topology(one["topology"]),
                {info.creature_id: info for info in infos},
                one["facts"],
            )
        self.graphs = graphs
        self.is_current = self.is_current or bool(report.get("full"))
        now = {one.creature_id: one.graph_id for one in self.creatures()}
        note_ended(self.went_on, before, now)
        tells: list[Callable[[], None]] = [partial(t, changed) for t in self.on_change]
        if report.get("full"):
            tells += self.on_start
        for tell in tells:
            try:
                tell()
            except Exception:
                logger.exception("a change of the sessions was not taken in")

    def creatures(self) -> list[CreatureInfo]:
        return [
            self._as_known(one)
            for graph in self.graphs.values()
            for one in graph.creatures.values()
        ]

    def creature(self, creature_id: str) -> CreatureInfo | None:
        for graph in self.graphs.values():
            if (found := graph.creatures.get(creature_id)) is not None:
                return self._as_known(found)
        return None

    def _as_known(self, creature: CreatureInfo) -> CreatureInfo:
        if self.is_current:
            return creature
        return replace(creature, turn=rested(creature.turn), stopped_drives=())

    def facts(self, graph_id: str) -> Mapping[str, Any] | None:
        """What Studio told of a session; None when the node does not run it."""
        found = self.graphs.get(graph_id)
        return None if found is None else found.facts

    def path(self, graph_id: str) -> Path | None:
        """The file of a session; None when the node does not run it, or has none."""
        path = (self.facts(graph_id) or {}).get("path")
        return Path(path) if path else None


__all__ = ["KnownGraph", "OwnDirectory", "rested"]
