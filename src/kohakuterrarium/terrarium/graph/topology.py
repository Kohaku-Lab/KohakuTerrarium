"""Pure-data topology model for the Terrarium runtime engine.

Model engine topology as connected creature-and-channel graphs.

This layer stores opaque IDs rather than live agents, keeping topology independent
of the runtime. Connections can merge graphs, while disconnections and removals
can split them; the resulting deltas drive session-store coordination.
"""

from collections import deque
from collections.abc import Collection, Mapping
from dataclasses import dataclass, field, replace
from typing import Any
from uuid import uuid4

from kohakuterrarium.utils.ordered_set import OrderedSet


@dataclass(frozen=True)
class Attendance:
    """One creature that joined or left a channel at ``ts``."""

    creature_id: str
    name: str
    ts: float
    joined: bool


@dataclass(frozen=True)
class ChannelInfo:
    """Static metadata about a channel.

    Graph topology channels are always broadcast — every listener
    receives every send. Channel-kind variants (queue) live in
    :mod:`core.channel` for sub-agent private comms only.
    """

    name: str
    description: str = ""
    # The per-creature channel a recipe creates, named after its creature.
    direct: bool = False
    # The creature the channel belongs to; None leaves it to privileged ones.
    creator: str | None = None
    # Only the creator's line and privileged creatures add members to it.
    closed: bool = False
    # Who joined and left, oldest first; None when nobody recorded it.
    attendance: tuple[Attendance, ...] | None = None
    # The names it had before in this run, oldest first.
    former: tuple[str, ...] = ()
    # When its messages are read (core/config/attention.py); None as KT has it.
    attention: dict[str, Any] | None = None


def direct_channel_description(creature_name: str) -> str:
    """Description a recipe gives the direct channel it creates for a creature."""
    return f"Direct channel to {creature_name}"


def is_legacy_direct_channel(
    name: str, description: str, creature_names: set[str] | frozenset[str]
) -> bool:
    """Recognise a recipe direct channel saved before ``direct`` was recorded."""
    return name in creature_names and description == direct_channel_description(name)


@dataclass
class GraphTopology:
    """One connected component of the engine.

    Pure data — no live agent references. ``creature_ids`` are opaque
    strings the engine assigns; they are unique across the whole engine,
    not just this graph, and stay in the order they joined the graph.
    """

    graph_id: str
    creature_ids: OrderedSet[str] = field(default_factory=OrderedSet)
    channels: dict[str, ChannelInfo] = field(default_factory=dict)
    # creature_id -> set of channel names they listen to
    listen_edges: dict[str, set[str]] = field(default_factory=dict)
    # creature_id -> set of channel names they send to
    send_edges: dict[str, set[str]] = field(default_factory=dict)
    # child creature_id -> parent creature_id; a link connects like a channel.
    parent_links: dict[str, str] = field(default_factory=dict)
    # creature_id -> membership key; members sharing a key connect like a channel.
    member_groups: dict[str, str] = field(default_factory=dict)
    # Members that visit: they hold no creatures together and are never saved.
    guests: set[str] = field(default_factory=set)
    # The size its recipe plans for, kept across merges and splits; 0 means none.
    max_creatures: int = 0

    def __post_init__(self) -> None:
        if not isinstance(self.creature_ids, OrderedSet):
            self.creature_ids = OrderedSet(self.creature_ids)

    def has_creature(self, creature_id: str) -> bool:
        return creature_id in self.creature_ids

    def has_channel(self, name: str) -> bool:
        return name in self.channels

    @property
    def resident_ids(self) -> list[str]:
        """The members that belong to the graph, without its guests."""
        return [cid for cid in self.creature_ids if cid not in self.guests]


@dataclass
class TopologyState:
    """Engine-wide topology — collection of graphs + reverse index.

    Mutators are pure functions in this module so the model can be
    snapshot/copied for testing without aliasing issues.
    """

    graphs: dict[str, GraphTopology] = field(default_factory=dict)
    # creature_id -> graph_id
    creature_to_graph: dict[str, str] = field(default_factory=dict)
    # Ids the next split gives its new graphs, before minting any.
    reserved_graph_ids: list[str] = field(default_factory=list)
    # A graph that a merge ended -> the one it became part of.
    went_on: dict[str, str] = field(default_factory=dict)

    def graph_of(self, creature_id: str) -> GraphTopology:
        gid = self.creature_to_graph.get(creature_id)
        if gid is None:
            raise KeyError(f"creature {creature_id!r} not in any graph")
        return self.graphs[gid]

    def creature_count(self) -> int:
        return len(self.creature_to_graph)

    def graph_count(self) -> int:
        return len(self.graphs)


# ---------------------------------------------------------------------------
# delta types — describe the membership change a topology op caused
# ---------------------------------------------------------------------------


@dataclass
class TopologyDelta:
    """Result of a topology mutation describing the membership change.

    ``kind == "nothing"`` means no graph membership changed (e.g. a
    rewire inside one graph).  ``kind == "merge"`` means two or more
    graphs combined into one — ``old_graph_ids`` lists the original
    graphs and ``new_graph_ids`` has exactly one entry.  ``kind ==
    "split"`` means one graph fragmented into two or more —
    ``old_graph_ids`` has exactly one entry and ``new_graph_ids`` has
    the post-split graphs.

    Engine consumers (notably ``session_coord``) inspect ``kind`` to
    decide whether to copy session stores.
    """

    kind: str  # "nothing" | "merge" | "split"
    old_graph_ids: list[str] = field(default_factory=list)
    new_graph_ids: list[str] = field(default_factory=list)
    affected_creatures: set[str] = field(default_factory=set)
    old_creature_ids_by_graph: dict[str, OrderedSet[str]] = field(default_factory=dict)


# ---------------------------------------------------------------------------
# pure operations on TopologyState
# ---------------------------------------------------------------------------


def note_ended(
    went_on: dict[str, str], before: Mapping[str, str], now: Mapping[str, str]
) -> None:
    """Note in ``went_on`` where the creatures of ended graphs are; ``before`` and
    ``now`` map each creature to its graph."""
    running = set(now.values())
    for creature_id, graph_id in before.items():
        if graph_id not in running and creature_id in now:
            went_on[graph_id] = now[creature_id]
    for graph_id in running & went_on.keys():
        del went_on[graph_id]


def successor(went_on: dict[str, str], graph_id: str) -> str | None:
    """The graph one that ended is part of now, after any number of merges."""
    found = went_on.get(graph_id)
    while found in went_on:
        found = went_on[found]
    return found


def new_graph_id() -> str:
    """Mint a fresh graph id."""
    return f"graph_{uuid4().hex[:12]}"


def create_graph(state: TopologyState, graph_id: str) -> GraphTopology:
    """Create an empty graph with an explicit restore-time identifier."""
    if not graph_id:
        raise ValueError("graph_id must be non-empty")
    if graph_id in state.graphs:
        raise ValueError(f"graph {graph_id!r} already exists")
    graph = GraphTopology(graph_id=graph_id)
    state.graphs[graph_id] = graph
    return graph


def add_creature(
    state: TopologyState,
    creature_id: str,
    *,
    graph_id: str | None = None,
    guest: bool = False,
) -> str:
    """Add a creature.  Returns the graph_id it ended up in.

    ``graph_id=None`` creates a new singleton graph.  Otherwise the
    creature joins the named existing graph, with ``guest`` as a visitor.
    """
    if creature_id in state.creature_to_graph:
        raise ValueError(f"creature {creature_id!r} already exists")

    if graph_id is None:
        graph_id = new_graph_id()
        state.graphs[graph_id] = GraphTopology(graph_id=graph_id)
    elif graph_id not in state.graphs:
        raise KeyError(f"graph {graph_id!r} does not exist")

    g = state.graphs[graph_id]
    g.creature_ids.add(creature_id)
    if guest:
        g.guests.add(creature_id)
    g.listen_edges.setdefault(creature_id, set())
    g.send_edges.setdefault(creature_id, set())
    state.creature_to_graph[creature_id] = graph_id
    return graph_id


def remove_creature(
    state: TopologyState,
    creature_id: str,
    *,
    split: bool = True,
    heir: str | None = None,
) -> TopologyDelta:
    """Remove a creature from its graph.  Returns the resulting delta.

    May split the graph if removing the creature breaks connectivity
    (``split=False`` keeps the remaining members together — for undoing an
    add, which must restore the graph exactly). May leave the graph empty
    (the empty graph is dropped). Its children and channels go to its parent;
    ``heir`` names a parent that lives on another machine.
    """
    g = state.graph_of(creature_id)
    g.creature_ids.discard(creature_id)
    g.listen_edges.pop(creature_id, None)
    g.send_edges.pop(creature_id, None)
    heir = g.parent_links.pop(creature_id, None) or heir
    for child in [c for c, p in g.parent_links.items() if p == creature_id]:
        if heir not in g.creature_ids:
            del g.parent_links[child]
        else:
            g.parent_links[child] = heir
    for name, info in g.channels.items():
        if info.creator == creature_id:
            g.channels[name] = replace(info, creator=heir)
    g.member_groups.pop(creature_id, None)
    g.guests.discard(creature_id)
    state.creature_to_graph.pop(creature_id, None)

    if not g.creature_ids:
        del state.graphs[g.graph_id]
        return TopologyDelta(
            kind="nothing",
            old_graph_ids=[g.graph_id],
            affected_creatures={creature_id},
        )
    if not split:
        return TopologyDelta(
            kind="nothing",
            old_graph_ids=[g.graph_id],
            new_graph_ids=[g.graph_id],
            affected_creatures={creature_id},
        )

    return _normalize_components(state, g, affected={creature_id})


def link_parent(state: TopologyState, child_id: str, parent_id: str) -> bool:
    """Record ``parent_id`` as ``child_id``'s parent when both share a graph.

    The link keeps the pair in one connected component without a channel.
    Returns whether a link was recorded.
    """
    if child_id == parent_id:
        return False
    graph_id = state.creature_to_graph.get(child_id)
    if graph_id is None or state.creature_to_graph.get(parent_id) != graph_id:
        return False
    state.graphs[graph_id].parent_links[child_id] = parent_id
    return True


def enroll_members(state: TopologyState, graph_id: str) -> str:
    """Put every current member of a graph into one fresh membership group.

    Members of one group stay connected without a channel until each is
    removed. Returns the group key.
    """
    g = state.graphs.get(graph_id)
    if g is None:
        raise KeyError(f"graph {graph_id!r} does not exist")
    key = f"members_{uuid4().hex[:12]}"
    g.member_groups = {cid: key for cid in g.creature_ids}
    return key


def set_member_group(state: TopologyState, creature_id: str, key: str) -> None:
    """Restore a creature's saved membership key in its current graph."""
    state.graph_of(creature_id).member_groups[creature_id] = key


def add_channel(
    state: TopologyState,
    graph_id: str,
    name: str,
    *,
    description: str = "",
    direct: bool = False,
    creator: str | None = None,
    closed: bool | None = None,
    attendance: tuple[Attendance, ...] | None = (),
    attention: dict[str, Any] | None = None,
) -> ChannelInfo:
    """Declare a channel inside a graph.  Channel names are
    graph-unique; declaring a channel that already exists is an error.

    ``closed=None`` closes a direct channel and leaves any other open.
    """
    g = state.graphs.get(graph_id)
    if g is None:
        raise KeyError(f"graph {graph_id!r} does not exist")
    if name in g.channels:
        raise ValueError(f"channel {name!r} already declared in graph {graph_id!r}")
    info = ChannelInfo(
        name=name,
        description=description,
        direct=direct,
        creator=creator,
        closed=direct if closed is None else closed,
        attendance=attendance,
        attention=attention,
    )
    g.channels[name] = info
    return info


def update_channel(
    state: TopologyState,
    graph_id: str,
    name: str,
    *,
    description: str | None = None,
    closed: bool | None = None,
    attention: dict[str, Any] | None = None,
) -> ChannelInfo:
    """Change what is given of a channel; None keeps the rest."""
    g = state.graphs.get(graph_id)
    if g is None:
        raise KeyError(f"graph {graph_id!r} does not exist")
    if name not in g.channels:
        raise KeyError(f"channel {name!r} not in graph {graph_id!r}")
    info = g.channels[name]
    g.channels[name] = replace(
        info,
        description=info.description if description is None else description,
        closed=info.closed if closed is None else closed,
        attention=info.attention if attention is None else attention,
    )
    return g.channels[name]


def rename_channel(
    state: TopologyState, graph_id: str, old: str, new: str
) -> ChannelInfo:
    """Rename a channel and its edges; it keeps its place among the channels."""
    graph = state.graphs[graph_id]
    info = graph.channels[old]
    if old == new:
        return info
    if new in graph.channels:
        raise ValueError(f"channel {new!r} already declared in graph {graph_id!r}")
    before = [name for name in info.former if name != new]
    renamed = replace(info, name=new, former=(*before, old))
    names = list(graph.channels)
    graph.channels[new] = renamed
    del graph.channels[old]
    for name in names[names.index(old) + 1 :]:
        graph.channels[name] = graph.channels.pop(name)
    for edges in (graph.listen_edges, graph.send_edges):
        for names in edges.values():
            if old in names:
                names.remove(old)
                names.add(new)
    return renamed


def remove_channel(state: TopologyState, graph_id: str, name: str) -> TopologyDelta:
    """Remove a channel from a graph.

    Drops all listen/send edges that referenced the channel. May split
    the graph if removing it breaks connectivity.
    """
    g = state.graphs.get(graph_id)
    if g is None:
        raise KeyError(f"graph {graph_id!r} does not exist")
    if name not in g.channels:
        raise KeyError(f"channel {name!r} not in graph {graph_id!r}")
    affected: set[str] = set()
    for cid, listens in g.listen_edges.items():
        if name in listens:
            listens.discard(name)
            affected.add(cid)
    for cid, sends in g.send_edges.items():
        if name in sends:
            sends.discard(name)
            affected.add(cid)
    g.channels.pop(name)
    return _normalize_components(state, g, affected=affected)


def set_listen(
    state: TopologyState,
    creature_id: str,
    channel: str,
    *,
    listening: bool,
) -> None:
    """Toggle whether a creature listens to a channel in its graph.

    The channel must already exist in the creature's graph.
    """
    g = state.graph_of(creature_id)
    if channel not in g.channels:
        raise KeyError(f"channel {channel!r} not in graph {g.graph_id!r}")
    edges = g.listen_edges.setdefault(creature_id, set())
    if listening:
        edges.add(channel)
    else:
        edges.discard(channel)


def set_send(
    state: TopologyState,
    creature_id: str,
    channel: str,
    *,
    sending: bool,
) -> None:
    """Toggle whether a creature sends on a channel in its graph."""
    g = state.graph_of(creature_id)
    if channel not in g.channels:
        raise KeyError(f"channel {channel!r} not in graph {g.graph_id!r}")
    edges = g.send_edges.setdefault(creature_id, set())
    if sending:
        edges.add(channel)
    else:
        edges.discard(channel)


def connect(
    state: TopologyState,
    sender_id: str,
    receiver_id: str,
    *,
    channel: str | None = None,
) -> tuple[str, TopologyDelta]:
    """Connect two creatures via a channel.

    If they live in different graphs the graphs are merged first; the
    channel is then declared inside the merged graph and the
    sender/receiver edges are wired.  When ``channel`` is None an
    auto-named channel is created.

    Returns ``(channel_name, delta)``.
    """
    if sender_id not in state.creature_to_graph:
        raise KeyError(f"creature {sender_id!r} not in any graph")
    if receiver_id not in state.creature_to_graph:
        raise KeyError(f"creature {receiver_id!r} not in any graph")

    delta = _ensure_same_graph(state, sender_id, receiver_id)
    g = state.graph_of(sender_id)
    name = channel or f"{sender_id}__{receiver_id}__{uuid4().hex[:8]}"
    if name not in g.channels:
        add_channel(state, g.graph_id, name)
    g.send_edges.setdefault(sender_id, set()).add(name)
    g.listen_edges.setdefault(receiver_id, set()).add(name)
    if not delta.affected_creatures:
        delta.affected_creatures = {sender_id, receiver_id}
    return name, delta


def _is_heard(g: GraphTopology, channel: str, *, by_others_than: str) -> bool:
    return any(
        channel in heard
        for creature_id, heard in g.listen_edges.items()
        if creature_id != by_others_than
    )


def disconnect(
    state: TopologyState,
    sender_id: str,
    receiver_id: str,
    *,
    channel: str | None = None,
    heard_elsewhere: Collection[str] = (),
) -> TopologyDelta:
    """Drop the channel-mediated link between two creatures.

    ``receiver_id`` stops listening to ``channel``, or if ``None`` to every channel
    where ``sender_id`` sends.  The sender leaves a channel that no other creature
    listens to; those of other machines listen to ``heard_elsewhere``.  May split
    the graph.
    """
    g = state.graph_of(sender_id)
    if state.creature_to_graph.get(receiver_id) != g.graph_id:
        # already disconnected (different graphs)
        return TopologyDelta(kind="nothing")

    affected: set[str] = {sender_id, receiver_id}
    targets = (
        [channel]
        if channel is not None
        else sorted(
            g.send_edges.get(sender_id, set()) & g.listen_edges.get(receiver_id, set())
        )
    )
    for ch in targets:
        if ch in g.channels:
            g.listen_edges.get(receiver_id, set()).discard(ch)
            if ch not in heard_elsewhere and not _is_heard(
                g, ch, by_others_than=sender_id
            ):
                g.send_edges.get(sender_id, set()).discard(ch)

    return _normalize_components(state, g, affected=affected)


def drop_edges(
    state: TopologyState, channel: str, edges: list[tuple[str, str]]
) -> TopologyDelta:
    """Remove single ``(creature_id, "listen" | "send")`` edges; the graph may split."""
    for creature_id, direction in edges:
        if direction == "listen":
            set_listen(state, creature_id, channel, listening=False)
        else:
            set_send(state, creature_id, channel, sending=False)
    ids = {creature_id for creature_id, _ in edges}
    return _normalize_components(state, state.graph_of(edges[0][0]), affected=ids)


# ---------------------------------------------------------------------------
# component computation
# ---------------------------------------------------------------------------


def find_components(g: GraphTopology) -> list[OrderedSet[str]]:
    """Return the connected components of a graph, members in graph order.

    Two creatures are connected when they share at least one channel
    (either side listening or sending), one is the other's parent, or
    both are in one membership group.
    A guest's channels connect nobody; the guest, with any creature that only
    it holds in the graph, stays in the largest component.
    Uses BFS over a bipartite adjacency.
    """
    if not g.creature_ids:
        return []

    # build creature-to-channels and channel-to-creatures maps
    c2ch: dict[str, set[str | tuple[str, str]]] = {cid: set() for cid in g.creature_ids}
    ch2c: dict[str | tuple[str, str], set[str]] = {name: set() for name in g.channels}
    # A parent link is a private two-member pseudo-channel.
    for child, parent in g.parent_links.items():
        if child in c2ch and parent in c2ch:
            link = ("parent", child)
            c2ch[child].add(link)
            c2ch[parent].add(link)
            ch2c[link] = {child, parent}
    # A membership group is a private pseudo-channel shared by its members.
    for cid, key in g.member_groups.items():
        if cid in c2ch:
            group = ("members", key)
            c2ch[cid].add(group)
            ch2c.setdefault(group, set()).add(cid)
    for cid, listens in g.listen_edges.items():
        if cid in g.guests:
            continue
        for ch in listens:
            if ch in ch2c:
                c2ch[cid].add(ch)
                ch2c[ch].add(cid)
    for cid, sends in g.send_edges.items():
        if cid in g.guests:
            continue
        for ch in sends:
            if ch in ch2c:
                c2ch[cid].add(ch)
                ch2c[ch].add(cid)

    visited: set[str] = set()
    components: list[OrderedSet[str]] = []
    for start in g.creature_ids:
        if start in visited:
            continue
        comp: set[str] = set()
        q: deque[str] = deque([start])
        while q:
            cur = q.popleft()
            if cur in visited:
                continue
            visited.add(cur)
            comp.add(cur)
            for ch in c2ch.get(cur, ()):
                for nxt in ch2c.get(ch, ()):
                    if nxt not in visited:
                        q.append(nxt)
        components.append(OrderedSet(c for c in g.creature_ids if c in comp))
    return _keep_guests(g, components) if g.guests else components


def _keep_guests(
    g: GraphTopology, components: list[OrderedSet[str]]
) -> list[OrderedSet[str]]:
    """Join every component that holds a guest to the one with most residents."""
    main = max(components, key=lambda comp: len(set(comp) - g.guests))
    joined = {
        c for comp in components if comp is main or g.guests & set(comp) for c in comp
    }
    return [
        OrderedSet(c for c in g.creature_ids if c in joined) if comp is main else comp
        for comp in components
        if comp is main or not g.guests & set(comp)
    ]


# ---------------------------------------------------------------------------
# internal helpers
# ---------------------------------------------------------------------------


def _ensure_same_graph(state: TopologyState, a: str, b: str) -> TopologyDelta:
    """Merge a's and b's graphs if they differ.  No-op if already same."""
    ga = state.creature_to_graph[a]
    gb = state.creature_to_graph[b]
    if ga == gb:
        return TopologyDelta(kind="nothing")
    return _merge_graphs(state, ga, gb)


def _merge_graphs(state: TopologyState, a: str, b: str) -> TopologyDelta:
    """Merge graph ``b`` into graph ``a``.  Channel names must not
    collide between the two graphs (an engine-level invariant —
    callers prefix channel names with creature ids when in doubt).
    ``b``'s creatures come after ``a``'s, each side in its own order.
    """
    ga = state.graphs[a]
    gb = state.graphs[b]
    overlap = set(ga.channels) & set(gb.channels)
    if overlap:
        raise ValueError(
            f"cannot merge graphs {a!r} and {b!r}: channel name(s) "
            f"collide: {sorted(overlap)}"
        )
    # All creatures in both graphs end up sharing a new session store
    # after a merge, so they all count as "affected" for session_coord.
    old_creature_ids_by_graph = {a: ga.creature_ids.copy(), b: gb.creature_ids.copy()}
    affected: set[str] = set(ga.creature_ids) | set(gb.creature_ids)
    ga.creature_ids.update(gb.creature_ids)
    ga.channels.update(gb.channels)
    for cid, listens in gb.listen_edges.items():
        ga.listen_edges.setdefault(cid, set()).update(listens)
    for cid, sends in gb.send_edges.items():
        ga.send_edges.setdefault(cid, set()).update(sends)
    ga.parent_links.update(gb.parent_links)
    ga.member_groups.update(gb.member_groups)
    ga.max_creatures = max(ga.max_creatures, gb.max_creatures)
    ga.guests |= gb.guests
    for cid in gb.creature_ids:
        state.creature_to_graph[cid] = a
    del state.graphs[b]
    note_ended(
        state.went_on, dict.fromkeys(gb.creature_ids, b), state.creature_to_graph
    )
    return TopologyDelta(
        kind="merge",
        old_graph_ids=[a, b],
        new_graph_ids=[a],
        affected_creatures=affected,
        old_creature_ids_by_graph=old_creature_ids_by_graph,
    )


def _normalize_components(
    state: TopologyState, g: GraphTopology, *, affected: set[str]
) -> TopologyDelta:
    """Re-check ``g``'s connectivity; if it has fragmented, split it
    into separate graphs and return a split delta.  Otherwise no-op.
    """
    components = find_components(g)
    if len(components) <= 1:
        return TopologyDelta(
            kind="nothing",
            old_graph_ids=[g.graph_id],
            new_graph_ids=[g.graph_id],
            affected_creatures=affected,
        )

    # snapshot everything we need BEFORE we mutate g
    old_channels = dict(g.channels)
    old_listen = {cid: set(edges) for cid, edges in g.listen_edges.items()}
    old_send = {cid: set(edges) for cid, edges in g.send_edges.items()}
    old_links = dict(g.parent_links)
    old_groups = dict(g.member_groups)
    old_guests = set(g.guests)
    everyone = set(g.creature_ids)
    original_id = g.graph_id

    # biggest component keeps the original graph_id
    components.sort(key=len, reverse=True)
    keep = components[0]
    new_ids: list[str] = [original_id]

    # rewrite original graph to keep only the largest component
    g.creature_ids = keep
    g.listen_edges = {cid: set(old_listen.get(cid, ())) for cid in keep}
    g.send_edges = {cid: set(old_send.get(cid, ())) for cid in keep}
    g.parent_links = {c: p for c, p in old_links.items() if c in keep}
    g.member_groups = {c: k for c, k in old_groups.items() if c in keep}
    g.guests = old_guests & set(keep)
    g.channels = _component_channels(
        keep, old_channels, old_listen, old_send, everyone - set(keep)
    )

    # spawn new graphs for the other components
    for comp in components[1:]:
        reserved = state.reserved_graph_ids
        new_id = reserved.pop(0) if reserved else new_graph_id()
        comp_listen = {cid: set(old_listen.get(cid, ())) for cid in comp}
        comp_send = {cid: set(old_send.get(cid, ())) for cid in comp}
        new_g = GraphTopology(
            graph_id=new_id,
            creature_ids=comp,
            channels=_component_channels(
                comp, old_channels, comp_listen, comp_send, everyone - set(comp)
            ),
            listen_edges=comp_listen,
            send_edges=comp_send,
            parent_links={c: p for c, p in old_links.items() if c in comp},
            member_groups={c: k for c, k in old_groups.items() if c in comp},
            max_creatures=g.max_creatures,
            guests=old_guests & set(comp),
        )
        state.graphs[new_id] = new_g
        for cid in comp:
            state.creature_to_graph[cid] = new_id
        new_ids.append(new_id)

    # On a split, every creature from the original graph ends up in a
    # new (or shrunk) graph with a freshly-copied session store, so
    # they're all "affected" for session_coord purposes.
    full_affected = set(affected) | set(old_listen.keys()) | set(old_send.keys())
    return TopologyDelta(
        kind="split",
        old_graph_ids=[original_id],
        new_graph_ids=new_ids,
        affected_creatures=full_affected,
    )


def _component_channels(
    creatures: OrderedSet[str],
    channels: dict[str, ChannelInfo],
    listen: dict[str, set[str]],
    send: dict[str, set[str]],
    parted: set[str],
) -> dict[str, ChannelInfo]:
    """The channels ``creatures`` use, without a creator that is among ``parted``."""
    used: set[str] = set()
    for cid in creatures:
        used.update(listen.get(cid, ()))
        used.update(send.get(cid, ()))
    return {
        name: (replace(info, creator=None) if info.creator in parted else info)
        for name, info in channels.items()
        if name in used
    }
