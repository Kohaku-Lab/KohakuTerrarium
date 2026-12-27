"""A shell over a real graph, without a terminal."""

from dataclasses import replace
from types import SimpleNamespace

from kohakuterrarium.core.config.attention import changed_block, without_time
from kohakuterrarium.core.config.types import SpawnConfig
from kohakuterrarium.terminal.ktui.asks import Asks
from kohakuterrarium.terminal.ktui.history.gone import Gone
from kohakuterrarium.terminal.ktui.history.spent import Usage
from kohakuterrarium.terrarium.graph.topology import ChannelInfo, GraphTopology


def entry(cid, privileged=False, busy=False, running=True, guest=None, absence=None):
    view = SimpleNamespace(
        name=cid, usage=Usage(), jobs={}, queued_count=0, outage=None
    )
    agent = SimpleNamespace(_running=running, busy=busy, remote_memory={"notes": []})
    creature = SimpleNamespace(
        creature_id=cid,
        is_privileged=privileged,
        generation=1,
        spawn=SpawnConfig(),
        agent=agent,
        graph_id="g",
        guest=guest,
        absence=absence,
    )
    return SimpleNamespace(creature=creature, view=view, agent=agent)


class Engine:
    """The engine calls the Graph page makes, on ``graph``; ``history`` by channel."""

    def __init__(self, graph):
        self.graph = graph
        self.history = {}

    def get_graph(self, graph_id):
        return self.graph

    def copies_left(self, creature_ids):
        return []

    def channel(self, graph_id, name):
        if name not in self.graph.channels:
            raise KeyError(name)
        return SimpleNamespace(history=self.history.get(name, []))

    async def wire_creature(self, graph_id, cid, channel, direction, *, enabled=True):
        if channel not in self.graph.channels:
            raise KeyError(f"no #{channel}")
        table = {"send": self.graph.send_edges, "listen": self.graph.listen_edges}
        edges = table[direction].setdefault(cid, set())
        (edges.add if enabled else edges.discard)(channel)

    async def add_channel(self, graph_id, name, description=""):
        self.graph.channels[name] = ChannelInfo(name, description)

    async def update_channel(self, graph_id, name, **changes):
        known = self.graph.channels[name]
        if "attention" in changes:
            said = changed_block(known.attention, changes["attention"], 1.0)
            changes["attention"] = without_time(said) or None
        self.graph.channels[name] = replace(known, **changes)

    async def remove_channel(self, graph_id, name):
        del self.graph.channels[name]


def shell(*entries, channels=("review", "tasks"), **graph):
    """``entries`` in one graph with ``channels``; the notices are in ``said``."""
    known = {e.creature.creature_id: e for e in entries}
    made = GraphTopology(
        "g",
        creature_ids=list(known),
        channels={c: ChannelInfo(c) for c in channels},
        **graph,
    )
    said = []
    here = SimpleNamespace(
        entries=known,
        focus_id=next(iter(known), ""),
        engine=Engine(made),
        interactions=SimpleNamespace(items=[]),
        is_busy=lambda e: e.agent.busy,
        said=said,
        app=SimpleNamespace(notify=lambda text, level: said.append(text)),
        sync_creatures=lambda: None,
        splits=SimpleNamespace(moved={}),
        kept=SimpleNamespace(now=lambda name: None),
        spawn=lambda coro: coro.close(),
    )
    here.asks, here.gone = Asks(here), Gone(here)
    return here
