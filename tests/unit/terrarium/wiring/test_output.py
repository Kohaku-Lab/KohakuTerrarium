"""Unit tests for :mod:`kohakuterrarium.terrarium.wiring.output`."""

import asyncio
from dataclasses import dataclass
from types import SimpleNamespace

import pytest

from kohakuterrarium.core.output_wiring import ROOT_TARGET, OutputWiringEntry
from kohakuterrarium.terrarium.wiring.output import (
    TerrariumOutputWiringResolver,
)
from kohakuterrarium.terrarium.graph.topology import GraphTopology, TopologyState

# ── fakes ─────────────────────────────────────────────────────────


@dataclass
class _FakeConfig:
    name: str = "alice"


class _FakeAgent:
    def __init__(self, name="alice", running=True, creature_id=None):
        self.config = _FakeConfig(name=name)
        self._running = running
        self._creature_id = creature_id or name
        self.events = []

    def post_event(self, event):
        self.events.append(event)


class _FakeCreature:
    def __init__(self, name, *, is_privileged=False, graph_id=None, creature_id=None):
        self.name = name
        self.is_privileged = is_privileged
        self.graph_id = graph_id
        self.creature_id = creature_id or name
        self.agent = _FakeAgent(name=name, creature_id=self.creature_id)


async def _emit(resolver, entry, *, source="alice", content="hi"):
    await resolver.emit(
        source=source,
        content=content,
        source_event_type="text",
        turn_index=1,
        entries=[entry],
    )
    await asyncio.sleep(0)
    await asyncio.sleep(0)


# ── _resolve_target ──────────────────────────────────────────────


class TestResolveTarget:

    async def test_root_is_the_one_of_the_senders_graph(self):
        """The topology decides, not the graph that a handle still names."""
        ra = _FakeCreature("ra", is_privileged=True, graph_id="stale")
        rb = _FakeCreature("rb", is_privileged=True, graph_id="g2")
        source = _FakeCreature("src", graph_id="g2")
        topology = TopologyState(
            graphs={
                "g1": GraphTopology(graph_id="g1", creature_ids={"ra", "src"}),
                "g2": GraphTopology(graph_id="g2", creature_ids={"rb"}),
            },
            creature_to_graph={"ra": "g1", "rb": "g2", "src": "g1"},
        )
        r = TerrariumOutputWiringResolver(
            {"ra": ra, "rb": rb, "src": source},
            engine=SimpleNamespace(_topology=topology),
        )
        for sender in ("src", "forged"):
            await _emit(r, OutputWiringEntry(to=ROOT_TARGET), source=sender)
        assert [len(c.agent.events) for c in (ra, rb)] == [1, 0]

    @pytest.mark.parametrize(
        "called", [{"creature_id": ROOT_TARGET}, {"name": ROOT_TARGET}, {}]
    )
    async def test_of_several_that_may_be_root_one_is_meant(self, called):
        """The one called so, else the first by its id."""
        ids = ("c1", "a1", "b1")
        given = [{"name": f"n-{one}", "creature_id": one} for one in ids]
        given[2] |= called
        several = [_FakeCreature(**one, is_privileged=True) for one in given]
        graph = GraphTopology("g1", creature_ids={c.creature_id for c in several})
        topology = TopologyState(
            graphs={"g1": graph},
            creature_to_graph=dict.fromkeys(graph.creature_ids, "g1"),
        )
        resolver = TerrariumOutputWiringResolver(
            {c.creature_id: c for c in several},
            engine=SimpleNamespace(_topology=topology),
        )
        await _emit(resolver, OutputWiringEntry(to=ROOT_TARGET), source="c1")
        [meant] = [c for c in several if c.agent.events]
        assert meant is several[2 if called else 1]


# ── emit ─────────────────────────────────────────────────────────


class TestEmit:

    @pytest.mark.parametrize(
        ("entry", "arrives"),
        [
            (OutputWiringEntry(to="bob"), ["bob"]),
            (OutputWiringEntry(to="stopped"), []),
            (OutputWiringEntry(to="nobody"), []),
            (OutputWiringEntry(to="alice"), []),
            (OutputWiringEntry(to="alice", allow_self_trigger=True), ["alice"]),
        ],
    )
    async def test_who_gets_the_end_of_a_turn(self, entry, arrives):
        there = {name: _FakeCreature(name) for name in ("alice", "bob", "stopped")}
        there["stopped"].agent._running = False
        await _emit(TerrariumOutputWiringResolver(there), entry)
        assert [name for name, c in there.items() if c.agent.events] == arrives

    async def test_a_note_reaches_the_receiver_under_every_template(self):
        forwarded = []

        class Forwarder:
            def peer_for_target(self, target, **kwargs):
                return "worker" if target == "far" else None

            async def forward_event(self, **kwargs):
                forwarded.append(kwargs["event"])

        bob = _FakeCreature("bob")
        topology = TopologyState(
            graphs={"g": GraphTopology(graph_id="g", creature_ids={"alice", "bob"})},
            creature_to_graph={"alice": "g", "bob": "g"},
        )
        engine = SimpleNamespace(
            _topology=topology, _output_wire_adapter=Forwarder(), _creatures={}
        )
        creatures = {"alice": _FakeCreature("alice"), "bob": bob}
        r = TerrariumOutputWiringResolver(creatures, engine=engine)
        entries = [
            OutputWiringEntry(to="bob"),
            OutputWiringEntry(to="bob", prompt="only {source}"),
            OutputWiringEntry(to="bob", with_content=False),
            OutputWiringEntry(to="far"),
        ]
        kwargs = dict(source_event_type="user_input", turn_index=1, entries=entries)
        for note in ("", "[cut short]"):
            await r.emit(source="alice", content="half", note=note, **kwargs)
            await asyncio.sleep(0)
            await asyncio.sleep(0)
        prompts = [event.prompt_override for event in bob.agent.events]
        prompts.append(forwarded[0]["prompt_override"])
        prompts.append(forwarded[1]["prompt_override"])
        plain, noted = prompts[:3] + prompts[6:7], prompts[3:6] + prompts[7:]
        assert plain == [
            "[output-wire from alice] half",
            "only alice",
            "[output-wire from alice] (turn-end signal, no content)",
            "[output-wire from alice] half",
        ]
        assert noted == [text + "\n\n[cut short]" for text in plain]
        assert [e.content for e in bob.agent.events] == ["half", "half", ""] * 2
        assert "note" not in bob.agent.events[0].context
        assert bob.agent.events[3].context["note"] == "[cut short]"
        assert forwarded[1]["context"]["note"] == "[cut short]"
        shown = [e.notice.metadata["content_preview"] for e in bob.agent.events]
        assert shown == ["half", "half", ""] + ["half\n[cut short]"] * 2 + [
            "[cut short]"
        ]

    async def test_the_event_carries_what_the_receiver_shows(self):
        bob = _FakeCreature("bob")
        r = TerrariumOutputWiringResolver({"bob": bob})
        await _emit(
            r, OutputWiringEntry(to="bob", with_content=True), content="x" * 500
        )
        notice = bob.agent.events[0].notice
        assert notice.activity == "wire_inbound"
        preview = notice.metadata["content_preview"]
        assert len(preview) <= 240 and preview.endswith("…")
        # A plain ``turn_index`` would be taken for a turn of the receiver.
        assert notice.metadata["source_turn_index"] == 1
        assert "turn_index" not in notice.metadata


# ── _log_task_error ──────────────────────────────────────────────


async def test_a_name_and_an_id_mean_only_one_of_the_same_graph():
    creatures = {
        cid: _FakeCreature(name, creature_id=cid)
        for cid, name in (("source", "source"), ("local", "worker"), ("far", "worker"))
    }
    topology = TopologyState(
        graphs={
            "g": GraphTopology(graph_id="g", creature_ids={"source", "local"}),
            "g2": GraphTopology(graph_id="g2", creature_ids={"far"}),
        },
        creature_to_graph={"source": "g", "local": "g", "far": "g2"},
    )
    engine = SimpleNamespace(_creatures=creatures, _topology=topology)
    r = TerrariumOutputWiringResolver(creatures, engine=engine)
    for target in ("worker", "far"):
        await _emit(r, OutputWiringEntry(to=target), source="source")
    assert len(creatures["local"].agent.events) == 1
    assert creatures["far"].agent.events == []
