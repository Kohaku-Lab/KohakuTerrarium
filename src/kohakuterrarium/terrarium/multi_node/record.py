"""What the host remembers of its workers beyond their connections.

A worker that is away keeps its creatures, graphs and team links until it comes
back. A graph the user resumed on another worker belongs there from then on, also
against the worker that ran it before.
"""

import asyncio
import time
from collections import defaultdict
from collections.abc import (
    AsyncIterator,
    Callable,
    Collection,
    Iterable,
    Iterator,
    Mapping,
)
from contextlib import asynccontextmanager, contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any, Protocol

from kohakuterrarium.terrarium.graph.topology import note_ended
from kohakuterrarium.terrarium.multi_node.cluster import groups_of
from kohakuterrarium.terrarium.multi_node.away.deleted_channels import DeletedChannels
from kohakuterrarium.terrarium.multi_node.away.heirs import Heirs
from kohakuterrarium.terrarium.multi_node.late import LateMachines
from kohakuterrarium.terrarium.multi_node.names import graph_homes
from kohakuterrarium.terrarium.multi_node.away.line_limits import WaitingLineLimits
from kohakuterrarium.terrarium.multi_node.away.notes import Note, Notes
from kohakuterrarium.terrarium.multi_node.away.removed_creatures import RemovedCreatures
from kohakuterrarium.terrarium.multi_node.renamed_channels import RenamedChannels
from kohakuterrarium.terrarium.multi_node.away.returns import GraphReturn, Returns
from kohakuterrarium.utils.logging import get_logger

if TYPE_CHECKING:
    from kohakuterrarium.terrarium.multi_node.service import (
        MultiNodeTerrariumService,
    )
    from kohakuterrarium.terrarium.service.dto import CreatureInfo

logger = get_logger(__name__)

# How long a change of a team waits for the files that name it.
SAVED_SECONDS = 5.0

# The name of this computer among the nodes.
HOST_NODE = "_host"

# Two worker graphs that are one team, and a channel one worker hears of another: the
# hearer, the sender, its graph, the name.
Link = frozenset[tuple[str, str]]
Subscription = tuple[str, str, str, str]


@dataclass(frozen=True)
class Bridge:
    """A channel that the graph ``hearer`` hears of the graph ``sender``."""

    hearer: tuple[str, str]
    sender: tuple[str, str]
    channel: str

    @property
    def link(self) -> Link:
        return frozenset({self.hearer, self.sender})

    @property
    def subscription(self) -> tuple[str, str, str, str]:
        return (self.hearer[0], *self.sender, self.channel)


@dataclass(frozen=True)
class Resumed:
    """The worker the user resumed a graph on, and what its copy held then.

    ``known`` counts the events of each namespace; None when that is not known.
    """

    node: str
    known: Mapping[str, int] | None


@dataclass(frozen=True)
class Asked:
    """One list of creatures: its place in the order of asking, and who was known."""

    number: int
    known: Mapping[str, Collection[str]]


@dataclass
class HostRecord:
    """The memory of one ``MultiNodeTerrariumService``."""

    # Creature or graph id -> (worker that is away, its graph).
    away: dict[str, tuple[str, str]] = field(default_factory=dict)
    # Worker that is away -> when it left, in seconds since the epoch.
    left: dict[str, float] = field(default_factory=dict)
    # What the absent workers' creatures are called: name -> (graph, worker, creature).
    names: dict[str, set[tuple[str, str, str]]] = field(default_factory=dict)
    # Worker -> its creatures as far as is known: listed last, or added since.
    creatures: dict[str, tuple["CreatureInfo", ...]] = field(default_factory=dict)
    # A graph that ended -> the one its creatures were in after that.
    went_on: dict[str, str] = field(default_factory=dict)
    # How many lists were asked for, and worker -> the newest one it answered.
    lists: int = 0
    answered: dict[str, int] = field(default_factory=dict)
    # Connected worker -> set when it did not delete what was deleted here.
    not_deleted: defaultdict[str, asyncio.Event] = field(
        default_factory=lambda: defaultdict(asyncio.Event)
    )
    # Who answers late, and what it said last.
    late: LateMachines = field(default_factory=LateMachines)
    # Connected workers that said what they run since they joined.
    listed: set[str] = field(default_factory=set)
    resumed: dict[str, Resumed] = field(default_factory=dict)
    links: dict[Link, int] = field(default_factory=dict)
    # With the graphs of the hearer that hear by it, as ``_cross_subs`` of the service.
    subscriptions: dict[Subscription, frozenset[str]] = field(default_factory=dict)
    # Channels to pass on once both graphs run: the process of one had ended, or it
    # was away when they became a team.
    unheard: set[Bridge] = field(default_factory=set)
    # What a machine may still hear of a graph it is no team with any more, and the
    # graph that heard it (None: any), ended when both machines are there.
    unended: dict[Subscription, str | None] = field(default_factory=dict)
    # Graphs in a team that their workers, started again, do not run yet.
    awaited: set[tuple[str, str]] = field(default_factory=set)
    # Those that did not run when their worker went away, and whose team was resumed
    # since: a list without them does not say that they ended.
    expected: set[tuple[str, str]] = field(default_factory=set)
    # Graphs that a resume is starting on a worker: what it lists of them is not whole.
    adopting: set[tuple[str, str]] = field(default_factory=set)
    # Workers from before this host started that did not say yet what they run.
    unseen: set[str] = field(default_factory=set)
    # What is to come back by itself, and what failed to.
    returns: Returns = field(default_factory=Returns)
    # What graphs that did not run have to delete when they are back.
    deleted_channels: DeletedChannels = field(default_factory=DeletedChannels)
    # What such graphs have to rename.
    renamed_channels: RenamedChannels = field(default_factory=RenamedChannels)
    # What machines that could not be reached have to remove when they are back.
    removed_creatures: RemovedCreatures = field(default_factory=RemovedCreatures)
    # The spawn limits that parts of a line have to take when they are back.
    line_limits: WaitingLineLimits = field(default_factory=WaitingLineLimits)
    # Who has the children of removed creatures.
    heirs: Heirs = field(default_factory=Heirs)
    # Worker -> the key of its process when it listed its creatures last.
    processes: dict[str, str] = field(default_factory=dict)
    # Workers that joined and are still asked what they run.
    joining: set[str] = field(default_factory=set)
    # One for each start or resume whose sessions may run before their team is known.
    gathering: set[object] = field(default_factory=set)
    # Graphs that run again while the absent members of their team are not known yet.
    assembling: set[str] = field(default_factory=set)
    # Workers that told the teams they had before this host started.
    told_teams: set[str] = field(default_factory=set)
    # The worker a saved session names, empty when none; asked in a dispute.
    saved_owner: Callable[[str], str] = lambda _graph_id: ""
    # The name the user gave a session, empty when none.
    saved_title: Callable[[str], str] = lambda _graph_id: ""
    # What a graph had recorded when another machine took it from a worker.
    saved_ends: Callable[[str, str], Mapping[str, int] | None] = (
        lambda _graph_id, _node_id: None
    )

    @contextmanager
    def gathers(self) -> Iterator[None]:
        """While sessions come back, any of them may miss members of its team."""
        mark = object()
        self.gathering.add(mark)
        try:
            yield
        finally:
            self.gathering.discard(mark)

    @contextmanager
    def assembles(self, graph_ids: Collection[str]) -> Iterator[None]:
        """While these graphs come back, before their team is known."""
        new = set(graph_ids) - self.assembling
        self.assembling |= new
        try:
            yield
        finally:
            self.assembling -= new

    @property
    def notes(self) -> tuple[Notes[Any], ...]:
        """What machines still have to do, by kind."""
        return (
            self.renamed_channels,
            self.deleted_channels,
            self.removed_creatures,
            self.line_limits,
        )

    @property
    def not_whole(self) -> set[tuple[str, str]]:
        """The graphs that their workers do not run yet, or only a part of."""
        return self.awaited | self.adopting

    def is_expected(self, place: tuple[str, str]) -> bool:
        """Whether a graph of a team ended with its worker's process and that, which is
        there again, is about to bring it back or just does."""
        returns = self.returns
        if (
            place not in self.awaited
            or place in returns.failed.keys() | returns.given_up
        ):
            return False
        return place[0] in returns.settling or self.is_rejoining(place)

    def is_rejoining(self, place: tuple[str, str]) -> bool:
        """Whether a graph of a team is just being brought back, and did not fail to."""
        out = self.returns.failed.keys() | self.returns.given_up
        if place not in self.awaited or place in out:
            return False
        return bool(self.gathering) or place in self.returns.rejoining

    def coming(self) -> dict[tuple[str, str], tuple["CreatureInfo", ...]]:
        """The graphs that a machine which is there again is about to bring back or just
        does, with the creatures of each."""
        return {
            place: creatures
            for place, creatures in list(self.returns.had.items())
            if self.is_expected(place)
            or place[1] in self.returns.still_coming(place[0])
        }

    def is_missed(self, target: str | tuple[str, str]) -> bool:
        """Whether a creature, or a graph and its channel, is away, on its way back or
        failed to come back. Away is also what a machine that just joined has not listed.
        """
        if self.holder(target[0] if isinstance(target, tuple) else target) is not None:
            return True
        failed = {place: why.creatures for place, why in self.returns.failed.items()}
        missed = {**self.coming(), **failed}
        if isinstance(target, tuple):
            return any(graph_id == target[0] for _node, graph_id in missed)
        return any(one.creature_id == target for on in missed.values() for one in on)

    def leave(self, service: "MultiNodeTerrariumService", node_id: str) -> None:
        """Keep what the service knows of a worker that goes away."""
        self.left[node_id] = time.time()
        self.listed.discard(node_id)
        self.late.forget(node_id)
        for name, entries in service._creature_name_cache.items():
            here = {entry for entry in entries if entry[1] == node_id}
            before = {e for e in self.names.pop(name, ()) if e[1] != node_id}
            if here or before:
                self.names[name] = here | before
            for graph_id, node, creature_id in here:
                self.away[creature_id] = self.away[graph_id] = (node, graph_id)
        refs = getattr(service, "_cluster_link_refs", {})
        for link in service._cluster_links:
            if any(node == node_id for node, _graph in link):
                self.links[link] = refs.get(link, 1)
        for key, graphs in service._cross_subs.items():
            if node_id in key[:2]:
                self.subscriptions[key] = self.subscriptions.get(key, graphs) | graphs

    def add_creature(self, node_id: str, info: "CreatureInfo") -> None:
        """Know a creature that was just started, before its worker lists it."""
        self.drop_creature(info.creature_id)
        self.creatures[node_id] = (*self.creatures.get(node_id, ()), info)

    def ask(self) -> Asked:
        """Begin a list; its answers may come after those of a later one."""
        self.lists += 1
        known = {n: {o.creature_id for o in on} for n, on in self.creatures.items()}
        return Asked(self.lists, known)

    def current(
        self,
        node_id: str,
        asked: Asked,
        answer: "tuple[CreatureInfo, ...] | BaseException",
    ) -> "tuple[CreatureInfo, ...] | BaseException":
        """What a node runs by its answer and by what is known since it was asked.

        A graph that a resume is still starting there does not run yet.
        """
        # One that is away is only expected there.
        now = tuple(
            one
            for one in self.creatures.get(node_id, ())
            if one.creature_id not in self.away
        )
        if self.answered.get(node_id, 0) > asked.number:
            return now
        if isinstance(answer, BaseException):
            return answer
        self.answered[node_id] = asked.number
        answer = tuple(o for o in answer if (node_id, o.graph_id) not in self.adopting)
        before = {o.creature_id for o in answer} | set(asked.known.get(node_id, ()))
        return (*answer, *(o for o in now if o.creature_id not in before))

    def listed_by(self, node_id: str, infos: Collection["CreatureInfo"]) -> None:
        """Take in the creatures of a node, and where those of ended graphs are now."""
        before = {o.creature_id: o.graph_id for o in self.creatures.get(node_id, ())}
        note_ended(self.went_on, before, {o.creature_id: o.graph_id for o in infos})
        self.creatures[node_id] = tuple(infos)

    def drop_creature(self, creature_id: str) -> None:
        """Forget a creature that was removed."""
        for node_id, listed in self.creatures.items():
            if any(one.creature_id == creature_id for one in listed):
                kept = (one for one in listed if one.creature_id != creature_id)
                self.creatures[node_id] = tuple(kept)
        for name, entries in list(self.names.items()):
            self.names[name] = {one for one in entries if one[2] != creature_id}
            if not self.names[name]:
                del self.names[name]

    def reported(
        self,
        service: "MultiNodeTerrariumService",
        reports: Mapping[str, Collection[str]],
    ) -> dict[str, str]:
        """Take in the creature and graph ids that workers say they run.

        Joins their teams again, and returns the worker of each graph that is back.
        """
        back = {}
        self.listed |= set(reports)
        self._await_restarted(service, reports)
        for node in reports:
            self.left.pop(node, None)
        for one, (node, graph) in list(self.away.items()):
            if node not in reports:
                continue
            del self.away[one]
            if one in reports[node] and one == graph:
                back[graph] = node
            elif one in reports[node]:
                service._home.setdefault(one, node)
        for link, refs in list(self.links.items()):
            if any(
                self._is_gone(node, graph, reports) or self.is_elsewhere(graph, node)
                for node, graph in link
            ):
                del self.links[link]
            elif all(self._is_back(node, graph, reports) for node, graph in link):
                del self.links[link]
                service._cluster_links.add(link)
                service._cluster_link_refs[link] = refs
        for key, graphs in list(self.subscriptions.items()):
            hearer, sender, graph, _channel = key
            if self._is_gone(sender, graph, reports):
                del self.subscriptions[key]
                self.unended[key] = None
            elif hearer in self.listed and self._is_back(sender, graph, reports):
                del self.subscriptions[key]
                service._cross_subs[key] = service._cross_subs.get(key, graphs) | graphs
        return back

    def _await_restarted(
        self,
        service: "MultiNodeTerrariumService",
        reports: Mapping[str, Collection[str]],
    ) -> None:
        """Note which graphs ended with the process of their worker, and which it is to
        bring back although that ran on."""
        running = {(node, one) for node, runs in reports.items() for one in runs}
        self.awaited -= running
        self.returns.settle(running)
        process_of = getattr(service._host, "client_instance", lambda _node: None)
        for node, runs in reports.items():
            before, now = self.processes.get(node), process_of(node) or ""
            self.processes[node] = now
            unseen = node in self.unseen
            self.unseen.discard(node)
            expected = {one for one in self.expected if one[0] == node}
            self.expected -= expected
            runs_on = before == now
            if node == HOST_NODE or runs_on and expected <= running:
                continue
            left = {held for held in self.away.values() if held[0] == node}
            ended = {held for held in left if held[1] not in runs}
            if runs_on:
                ended &= expected
            else:
                self.returns.cut_off |= ended
            self.returns.settling.add(node)
            self.returns.left[node] = self.left.get(node, 0.0)
            self._keep_creatures(ended)
            if not unseen and not runs_on:
                self.returns.asking |= ended
            for link in self.links:
                ended = {end for end in link if end[0] == node and end[1] not in runs}
                if runs_on:
                    ended &= expected
                if ended:
                    self.awaited |= ended
                    self.unheard |= self._bridges(service, link)
                    self._keep_creatures(ended)

    def _keep_creatures(self, places: Iterable[tuple[str, str]]) -> None:
        for node, graph_id in places:
            listed = self.creatures.get(node, ())
            if had := tuple(one for one in listed if one.graph_id == graph_id):
                self.returns.had[(node, graph_id)] = had

    def own_node_ended(self, service: "MultiNodeTerrariumService") -> None:
        """Note the channels nobody passes on since the process of this computer ended."""
        for link in service._cluster_links:
            if any(node == HOST_NODE for node, _graph in link):
                self.unheard |= self._bridges(service, link)

    def _bridges(self, service: "MultiNodeTerrariumService", link: Link) -> set[Bridge]:
        """The channels that pass between the two graphs of a link."""
        ends = tuple(link)
        return {
            Bridge(hearer, sender, key[3])
            for held in (self.subscriptions, service._cross_subs)
            for key, graphs in held.items()
            for hearer, sender in (ends, ends[::-1])
            if key[:3] == (hearer[0], *sender) and hearer[1] in graphs
        }

    def _is_gone(
        self, node: str, graph: str, reports: Mapping[str, Collection[str]]
    ) -> bool:
        """Whether a graph has ended for good, and not only with its process."""
        return (
            node != HOST_NODE
            and graph not in reports.get(node, (graph,))
            and (node, graph) not in self.not_whole
        )

    def _is_back(
        self, node: str, graph: str, reports: Mapping[str, Collection[str]]
    ) -> bool:
        """Whether a machine runs a graph by what it says now, or said since it joined."""
        if node in reports:
            return graph in reports[node]
        if node not in self.listed or (node, graph) in self.not_whole:
            return False
        return any(one.graph_id == graph for one in self.creatures.get(node, ()))

    def creatures_of(self, place: tuple[str, str]) -> tuple["CreatureInfo", ...]:
        """The creatures of a graph that is not there now, as they were known last."""
        if had := self.returns.creatures_of(place):
            return had
        node, graph_id = place
        listed = self.creatures.get(node, ())
        return tuple(one for one in listed if one.graph_id == graph_id)

    def holder(self, one: str) -> str | None:
        """The worker that is away with a creature or graph."""
        return self.away.get(one, (None,))[0]

    def worker_of(self, graph_id: str) -> str | None:
        """The worker of a graph that is away or has not listed what it runs yet.

        After a start of this host only the links of a team may name it.
        """
        links = list(self.links)
        linked = (node for link in links for node, g in link if g == graph_id)
        return self.holder(graph_id) or next(
            (node for node in linked if node != HOST_NODE), None
        )

    def absent_workers(self) -> list[dict[str, Any]]:
        """The workers that are away: when each was last seen, and its sessions.

        ``creatures`` maps each of its creatures to what it does to that one once it is
        back (``stop``, ``kill``, ``pause`` or nothing). ``removed`` are the sessions it
        still has whose creatures were all removed, and ``stopping`` maps those that
        stop as a whole to ``stop_session`` or ``end_session``.
        """
        found = []
        for node, at in sorted(self.left.items()):
            graphs = {g for n, g in self.away.values() if n == node}
            there = [o for o in self.creatures.get(node, ()) if o.graph_id in graphs]
            left = {one.graph_id for one in there}
            held = self.removed_creatures.held_back
            removed = (graphs - left) & self.removed_creatures.graphs()
            found.append(
                {
                    "node_id": node,
                    "last_seen": at,
                    "sessions": sorted(graphs - removed),
                    "creatures": {
                        one.creature_id: held(one.graph_id).get(one.creature_id, "")
                        for one in there
                    },
                    "removed": sorted(removed),
                    "stopping": self.removed_creatures.session_stops(graphs - removed),
                }
            )
        return found

    def going_on(self, service: "MultiNodeTerrariumService") -> set[str]:
        """The teams of which a part runs while the one they are called after does not."""
        links = {*service._cluster_links, *self.links}
        running = graph_homes(service).keys()
        teams = groups_of(links).items() if self.links else ()
        return {lead for lead, team in teams if lead not in running and team & running}

    def returning(
        self, service: "MultiNodeTerrariumService", node_id: str
    ) -> list[str]:
        """The graphs of a connected worker that ran there and are not back yet."""
        held = set()
        if node_id in self.left:
            held = {graph for node, graph in self.away.values() if node == node_id}
        homes = graph_homes(service)
        due = held | self.returns.still_coming(node_id)
        return sorted(graph for graph in due if homes.get(graph) != node_id)

    def away_at(self, name: str, graph_ids: Collection[str]) -> str:
        """The absent worker that runs a creature called ``name`` in those graphs."""
        return next(
            (
                node
                for graph, node, creature in self.names.get(name, ())
                if graph in graph_ids and self.away.get(creature) == (node, graph)
            ),
            "",
        )

    def place_away(
        self, name: str, graph_ids: Collection[str]
    ) -> tuple[str, str] | None:
        """Graph and absent worker of the one creature with that name or id."""
        held = {(graph, node) for graph, node, _creature in self.names.get(name, ())}
        if name in self.away:
            node, graph = self.away[name]
            held.add((graph, node))
        here = {one for one in held if one[0] in graph_ids and one[0] in self.away}
        return here.pop() if len(here) == 1 else None

    def team_of(self, service: "MultiNodeTerrariumService", graph_id: str) -> set[str]:
        """The graphs of one team, those of absent workers included."""
        links = {*getattr(service, "_cluster_links", ()), *self.links}
        for members in groups_of(links).values():
            if graph_id in members:
                return members
        return {graph_id}

    def is_elsewhere(self, graph_id: str, node_id: str) -> bool:
        """Whether the user resumed the graph on another worker than ``node_id``."""
        resumed = self.resumed.get(graph_id)
        return resumed is not None and resumed.node != node_id

    def ids_away(self, *, without: Collection[str] = ()) -> set[str]:
        """The creatures of absent workers, but for those of ``without`` graphs."""
        return {
            one
            for one, (_node, graph) in self.away.items()
            if one != graph and graph not in without
        }

    def forget(self, graph_ids: Iterable[str]) -> None:
        """Drop graphs that are gone for good."""
        gone = set(graph_ids)
        self.away = {one: at for one, at in self.away.items() if at[1] not in gone}
        self.links = {
            link: refs
            for link, refs in self.links.items()
            if not any(graph in gone for _node, graph in link)
        }
        self.subscriptions = {
            key: graphs
            for key, graphs in self.subscriptions.items()
            if key[2] not in gone
        }
        self.awaited = {end for end in self.awaited if end[1] not in gone}
        self.expected = {end for end in self.expected if end[1] not in gone}
        self.returns.settle_graphs(gone)
        for notes in self.notes:
            notes.forget(gone)
        self.unheard = {
            one
            for one in self.unheard
            if not any(graph in gone for _node, graph in one.link)
        }


def record_of(service: object) -> HostRecord:
    """The record of a service; an empty one for a service that has no workers."""
    return getattr(service, "_record", None) or HostRecord()


class TeamKeeper(Protocol):
    """Keeps in the saved sessions which of them, on which machines, are a team."""

    def look(self) -> None:
        """Save soon what changed."""

    def removed(self, graph_id: str, *, is_so: bool = True) -> None:
        """Save that the last creature of a graph was removed, or that it was not."""

    async def settled(self) -> None:
        """Return once everything that changed is saved."""

    async def close(self) -> None:
        """Save what there is, and nothing after that."""


class SettingsKeeper(Protocol):
    """Has the settings for the whole KT hold on every machine. ``choice_file`` gives the
    file with what its user said about asking."""

    choice_file: Callable[[], Path]

    async def tell(self, node: str) -> None:
        """Tell a worker that joined."""

    async def follow(self, node: str) -> None:
        """Tell a worker every change from then on."""

    async def bring_up_to_date(self, node: str) -> None:
        """Tell a worker now what changed since it was told last."""

    def heed(self, node: str, answer: Mapping[str, Any]) -> None:
        """Look at an answer of the user to a creature of ``node``."""


def teams_changed(service: object) -> None:
    """Have the files of sessions follow, where somebody keeps the teams in them."""
    teams = getattr(service, "saved_teams", None)
    if teams is not None:
        teams.look()
    names = getattr(service, "team_names", None)
    if names is not None:
        names.look()


def part_removed(service: object, graph_id: str, *, is_so: bool = True) -> None:
    """Have the file of a part say that its last creature was removed from the team, or
    that it was not, where somebody keeps the teams in the files."""
    if (teams := getattr(service, "saved_teams", None)) is not None:
        teams.removed(graph_id, is_so=is_so)


async def teams_saved(service: object) -> None:
    """Return once a host that is ended now would start again with the present teams.

    What cannot be saved for :data:`SAVED_SECONDS` is saved later.
    """
    teams = getattr(service, "saved_teams", None)
    if teams is None:
        return
    try:
        await asyncio.wait_for(teams.settled(), SAVED_SECONDS)
    except asyncio.TimeoutError:
        logger.warning("the teams of sessions are not saved yet")


@asynccontextmanager
async def changing_teams(service: Any) -> AsyncIterator[None]:
    """Hold off other changes of teams, and end once this one is saved."""
    async with service._cluster_lock():
        yield
    await teams_saved(service)


def awaited_graphs(service: object) -> set[str]:
    """Graphs whose worker is away, or that ended with its process and can be resumed."""
    record = record_of(service)
    return {graph for _node, graph in {*record.awaited, *record.away.values()}}


def cut_off_on(service: object, graph_id: str) -> str | None:
    """The machine whose process ended with a graph that did not come back yet."""
    held = record_of(service).returns.cut_off
    return next((node for node, graph in held if graph == graph_id), None)


def goes_on_at(service: object, graph_id: str, node: str) -> bool:
    """Whether creatures of a graph that comes back to ``node`` go on by themselves.

    They do when this host was down too, else when the user says so.
    """
    returns, place = record_of(service).returns, (node, graph_id)
    return place in returns.cut_off and place not in returns.asking


def is_being_resumed(service: object, graph_id: str) -> bool:
    """Whether a resume of the graph runs: which worker gets it is not settled yet."""
    claims = getattr(service, "_id_claims", ())
    return any(graph_id in claim.resumes for claim in claims)


@dataclass(frozen=True)
class GraphHeld:
    """Where one graph was, to put it back when a resume fails."""

    graph_id: str
    away: dict[str, tuple[str, str]]
    resumed: Resumed | None
    # Those of each kind in ``HostRecord.notes``.
    notes: tuple[tuple[Note, ...], ...] = ()
    links: Mapping[Link, int] = field(default_factory=dict)
    subscriptions: Mapping[Subscription, frozenset[str]] = field(default_factory=dict)
    unheard: frozenset[Bridge] = frozenset()
    awaited: frozenset[tuple[str, str]] = frozenset()
    returns: GraphReturn = field(default_factory=GraphReturn)


def held_before(service: object, graph_id: str) -> GraphHeld:
    """What the record says of a graph now."""
    record = record_of(service)
    away = {one: held for one, held in record.away.items() if held[1] == graph_id}
    noted = tuple(tuple(notes.of([graph_id])) for notes in record.notes)
    links = {
        link: refs
        for link, refs in record.links.items()
        if any(graph == graph_id for _node, graph in link)
    }
    # What it hears of a graph that runs counts as heard before it runs itself.
    subscriptions: dict[Subscription, frozenset[str]] = {}
    for held in (record.subscriptions, getattr(service, "_cross_subs", None) or {}):
        for key, graphs in held.items():
            if graph_id in (key[2], *graphs):
                its = graphs if key[2] == graph_id else frozenset({graph_id})
                subscriptions[key] = subscriptions.get(key, its) | its
    return GraphHeld(
        graph_id,
        away,
        record.resumed.get(graph_id),
        noted,
        links,
        subscriptions,
        frozenset(
            one
            for one in record.unheard
            if any(graph == graph_id for _node, graph in one.link)
        ),
        frozenset(end for end in record.awaited if end[1] == graph_id),
        record.returns.of(graph_id),
    )


def put_back(service: object, held: GraphHeld) -> None:
    """Undo :func:`resumed_on`, and what was forgotten of the graph since."""
    record = record_of(service)
    record.away |= held.away
    for link, refs in held.links.items():
        record.links.setdefault(link, refs)
    for key, graphs in held.subscriptions.items():
        record.subscriptions[key] = record.subscriptions.get(key, graphs) | graphs
    record.unheard |= held.unheard
    record.awaited |= held.awaited
    record.returns.put_back(held.returns)
    for notes, noted in zip(record.notes, held.notes):
        for note in noted:
            notes.add(note)
    if held.resumed is None:
        record.resumed.pop(held.graph_id, None)
    else:
        record.resumed[held.graph_id] = held.resumed


def resumed_at(service: Any, node_id: str) -> list[str]:
    """The graphs the user resumed last on ``node_id``."""
    record = getattr(service, "_record", None)
    resumed = {} if record is None else record.resumed
    return [graph for graph, one in resumed.items() if one.node == node_id]


def resumed_on(
    service: Any, graph_id: str, node_id: str, known: Mapping[str, int] | None = None
) -> None:
    """Record that the user resumed a graph on ``node_id``; no other worker has it now.

    One that was on another machine before is no part of its team any more.
    """
    record = getattr(service, "_record", None)
    if record is None:
        return
    record.resumed[graph_id] = Resumed(node_id, known)
    record.adopting.discard((node_id, graph_id))
    process = record.processes.get(node_id, "")
    record.removed_creatures.resumed(graph_id, node_id, process)
    record.away = {one: at for one, at in record.away.items() if at[1] != graph_id}
    record.returns.begin((node_id, graph_id))
    record.links = {
        link: refs
        for link, refs in record.links.items()
        if not any(graph == graph_id and node != node_id for node, graph in link)
    }
    teams_changed(service)
    for key, entries in list(service._creature_name_cache.items()):
        moved = {one for one in entries if one[0] == graph_id and one[1] != node_id}
        for _graph, node, creature_id in moved:
            if service._home.get(creature_id) == node:
                del service._home[creature_id]
        if moved == entries:
            del service._creature_name_cache[key]
        elif moved:
            service._creature_name_cache[key] = entries - moved


__all__ = [
    "Bridge",
    "GraphHeld",
    "HostRecord",
    "Resumed",
    "Subscription",
    "SettingsKeeper",
    "TeamKeeper",
    "awaited_graphs",
    "cut_off_on",
    "goes_on_at",
    "held_before",
    "is_being_resumed",
    "part_removed",
    "put_back",
    "record_of",
    "resumed_on",
    "teams_changed",
]
