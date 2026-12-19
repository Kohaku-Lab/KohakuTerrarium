"""Behaviour tests for the privileged ``group_*`` tool surface, driven
against a *real* :class:`Terrarium` engine via ``TestTerrariumBuilder``.

The existing ``test_tools_group_*`` files patch ``resolve_or_error`` and
``resolve_group_target`` to skip engine wiring — useful for branch
coverage but they never assert the actual invariants. These tests run
the tools through a live engine and assert the contract from CLAUDE.md:

- privileged-only ``group_*`` tools are registered only on privileged
  creatures (and ``send_channel`` / ``group_send`` on every creature);
- ``group_channel`` mutations keep the graph a connected component;
- ``group_status`` reports the caller's true group membership;
- ``group_channel(action='wire')`` cross-graph merges the two graphs;
- ``group_channel(action='unwire')`` of the only bridge auto-splits;
- exact ``EngineEvent`` kinds are emitted per mutation.
"""

import json
from pathlib import Path

from kohakuterrarium.builtins.tool_catalog import get_builtin_tool
from kohakuterrarium.core.registry import Registry
from kohakuterrarium.modules.tool.base import ToolContext
from kohakuterrarium.terrarium.tools import group as tg
from kohakuterrarium.terrarium.tools import channel as channel_mod
from kohakuterrarium.terrarium.tools import lifecycle as lifecycle_mod
from kohakuterrarium.terrarium.tools import send as send_mod
from kohakuterrarium.terrarium.tools import status as status_mod
from kohakuterrarium.terrarium.events import EventKind
from kohakuterrarium.core.config.serde import pack_agent_config
from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.terrarium.child_model import resolve_spawn_model
from kohakuterrarium.terrarium.creature.host import Creature
from kohakuterrarium.testing.terrarium import TestTerrariumBuilder, _FakeAgent


class _RegistryAgent:
    """Minimal agent-like with a real :class:`Registry` so the
    ``force_register_*`` helpers actually register tools."""

    def __init__(self):
        self.registry = Registry()
        self.executor = None


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------


def _ctx_for(engine, creature):
    """Build a ToolContext that resolves to ``creature`` in ``engine``."""
    env = engine._environments[creature.graph_id]
    return ToolContext(
        agent_name=creature.name,
        creature_id=creature.creature_id,
        session=None,
        working_dir=Path("."),
        environment=env,
    )


def _parse(result):
    return json.loads(result.output)


async def _privileged_pair():
    """Engine with a privileged ``root`` + worker ``bob`` in one graph."""
    t = await TestTerrariumBuilder().with_creature("root").with_creature("bob").build()
    t.get_creature("root").is_privileged = True
    return t


# ---------------------------------------------------------------------------
# registration tiers
# ---------------------------------------------------------------------------


class TestToolRegistrationTiers:
    def test_basic_tools_on_every_creature(self):
        """Every engine creature gets the communication tools and the tools
        to run a team of its own children; the rest stay privileged."""
        agent = _RegistryAgent()
        tg.force_register_basic_tools(agent)
        names = set(agent.registry.list_tools())
        assert names == set(tg.ENGINE_BASIC_TOOL_NAMES + tg.TEAM_TOOL_NAMES)
        assert "group_spawn_child" in names
        assert not names & {"group_add_node", "group_status", "group_wire"}
        assert not names & {"group_kill_node", "group_pause_node"}

    def test_privileged_tools_only_after_elevation(self):
        """``force_register_privileged_tools`` adds the full
        graph-mutating surface."""
        agent = _RegistryAgent()
        tg.force_register_privileged_tools(agent)
        names = set(agent.registry.list_tools())
        for priv in tg.PRIVILEGED_TOOL_NAMES:
            assert priv in names

    def test_register_is_idempotent(self):
        """Re-registering does not duplicate tools in the registry."""
        agent = _RegistryAgent()
        tg.force_register_group_tools(agent)
        first = sorted(agent.registry.list_tools())
        tg.force_register_group_tools(agent)
        assert sorted(agent.registry.list_tools()) == first

    def test_register_skips_already_present_tool(self):
        """A tool already in the registry is left untouched."""
        agent = _RegistryAgent()
        pre = get_builtin_tool("send_channel")
        agent.registry.register_tool(pre)
        tg.force_register_basic_tools(agent)
        # Still the same instance — not replaced.
        assert agent.registry.get_tool("send_channel") is pre

    def test_register_named_noop_without_registry(self):
        """A bare object with no ``registry`` is silently skipped."""

        class _Bare:
            registry = None
            executor = None

        # Must not raise.
        tg._register_named(_Bare(), tg.ENGINE_BASIC_TOOL_NAMES)

    def test_register_named_noop_when_register_not_callable(self):
        class _Reg:
            register_tool = "not callable"

        class _Agent:
            registry = _Reg()
            executor = None

        tg._register_named(_Agent(), tg.ENGINE_BASIC_TOOL_NAMES)


# ---------------------------------------------------------------------------
# group_status — real group snapshot
# ---------------------------------------------------------------------------


class TestGroupStatusBehaviour:
    async def test_status_lists_group_members_and_self(self):
        t = await _privileged_pair()
        try:
            root = t.get_creature("root")
            tool = status_mod.GroupStatusTool()
            result = await tool._execute({}, context=_ctx_for(t, root))
            body = _parse(result)
            assert body["self"]["creature_id"] == "root"
            assert body["self"]["is_privileged"] is True
            ids = {c["creature_id"] for c in body["creatures"]}
            # Both creatures share the graph → both in the snapshot.
            assert ids == {"root", "bob"}
            assert body["graph_id"] == root.graph_id
        finally:
            await t.shutdown()

    async def test_status_reports_each_members_parent(self):
        t = await _privileged_pair()
        try:
            root = t.get_creature("root")
            t.get_creature("bob").parent_creature_id = "root"
            result = await status_mod.GroupStatusTool()._execute(
                {}, context=_ctx_for(t, root)
            )
            parents = {
                c["creature_id"]: c["parent_id"] for c in _parse(result)["creatures"]
            }
            assert parents == {"root": None, "bob": "root"}
        finally:
            await t.shutdown()

    async def test_status_reports_channels_with_listeners_and_senders(self):
        t = await (
            TestTerrariumBuilder()
            .with_creature("root")
            .with_creature("bob")
            .with_channel("chat")
            .with_connection("root", "bob", channel="chat")
            .build()
        )
        t.get_creature("root").is_privileged = True
        try:
            root = t.get_creature("root")
            tool = status_mod.GroupStatusTool()
            result = await tool._execute({}, context=_ctx_for(t, root))
            body = _parse(result)
            chat = next(c for c in body["channels"] if c["name"] == "chat")
            # connect("root", "bob") → root sends, bob listens.
            assert "root" in chat["senders"]
            assert "bob" in chat["listeners"]
        finally:
            await t.shutdown()

    async def test_status_rejects_non_privileged_caller(self):
        """``group_status`` requires a privileged caller — a worker
        gets a clean error, not a snapshot."""
        t = await _privileged_pair()
        try:
            bob = t.get_creature("bob")  # not privileged
            tool = status_mod.GroupStatusTool()
            result = await tool._execute({}, context=_ctx_for(t, bob))
            assert result.error
            assert "privileged" in result.error
        finally:
            await t.shutdown()

    async def test_status_reports_output_wires(self):
        """An output-wire edge added via ``engine.wire_output`` shows up
        in the ``output_edges`` of the caller's group snapshot."""
        t = await _privileged_pair()
        try:
            root = t.get_creature("root")
            await t.wire_output("root", {"to": "bob", "with_content": True})
            tool = status_mod.GroupStatusTool()
            result = await tool._execute({}, context=_ctx_for(t, root))
            body = _parse(result)
            assert body["output_edges"]
            edge = body["output_edges"][0]
            assert edge["from"] == "root"
            assert edge["to"] == "bob"
        finally:
            await t.shutdown()

    async def test_status_include_history_serializes_messages(self):
        t = await (
            TestTerrariumBuilder()
            .with_creature("root")
            .with_creature("bob")
            .with_channel("chat")
            .with_connection("root", "bob", channel="chat")
            .build()
        )
        t.get_creature("root").is_privileged = True
        try:
            root = t.get_creature("root")
            # Push a message through the live channel.
            from kohakuterrarium.core.channel import ChannelMessage

            env = t._environments[root.graph_id]
            ch = env.shared_channels.get("chat")
            await ch.send(ChannelMessage(sender="root", content="你好，世界"))
            tool = status_mod.GroupStatusTool()
            result = await tool._execute(
                {"include_history": True, "history_limit": 5},
                context=_ctx_for(t, root),
            )
            body = _parse(result)
            chat = next(c for c in body["channels"] if c["name"] == "chat")
            assert chat["history"]
            assert chat["history"][0]["content"] == "你好，世界"
            # The model reads the raw text, so it must not be \u-escaped.
            assert "你好，世界" in result.output
            assert "\\u" not in result.output
        finally:
            await t.shutdown()


# ---------------------------------------------------------------------------
# group_channel — create / delete / wire / unwire on a live engine
# ---------------------------------------------------------------------------


class TestGroupChannelCreateDelete:
    async def test_create_channel_lands_in_topology(self):
        t = await _privileged_pair()
        try:
            root = t.get_creature("root")
            tool = channel_mod.GroupChannelTool()
            result = await tool._execute(
                {"action": "create", "channel": "ops", "description": "ops chan"},
                context=_ctx_for(t, root),
            )
            body = _parse(result)
            assert body["created"] == "ops"
            # The channel is now a real topology channel in the graph.
            graph = t.get_graph(root.graph_id)
            assert "ops" in graph.channels
            assert graph.channels["ops"].description == "ops chan"
        finally:
            await t.shutdown()

    async def test_delete_channel_removes_from_topology(self):
        t = await (
            TestTerrariumBuilder()
            .with_creature("root")
            .with_creature("bob")
            .with_channel("chat")
            .with_channel("ops")
            .with_connection("root", "bob", channel="chat")
            .build()
        )
        t.get_creature("root").is_privileged = True
        try:
            root = t.get_creature("root")
            tool = channel_mod.GroupChannelTool()
            result = await tool._execute(
                {"action": "delete", "channel": "ops"},
                context=_ctx_for(t, root),
            )
            body = _parse(result)
            assert body["deleted"] == "ops"
            assert "ops" not in t.get_graph(root.graph_id).channels
            # The graph stays a single connected component (chat still wires).
            assert len(t.list_graphs()) == 1
        finally:
            await t.shutdown()


class TestGroupChannelWire:
    async def test_intra_graph_wire_listen_adds_edge_and_emits(self):
        """``group_channel(action='wire', direction='listen')`` toggles
        the *target*'s listen edge and emits TOPOLOGY_CHANGED."""
        t = await (
            TestTerrariumBuilder()
            .with_creature("root")
            .with_creature("bob")
            .with_channel("chat")
            .build()
        )
        t.get_creature("root").is_privileged = True
        try:
            root = t.get_creature("root")
            bob = t.get_creature("bob")
            events = []
            t._subscribers.clear()

            # Subscribe before the mutation to capture the emit.
            import asyncio

            async def _collect():
                async for ev in t.subscribe():
                    events.append(ev)

            collector = asyncio.create_task(_collect())
            await asyncio.sleep(0)

            tool = channel_mod.GroupChannelTool()
            result = await tool._execute(
                {
                    "action": "wire",
                    "channel": "chat",
                    "creature_id": "bob",
                    "direction": "listen",
                },
                context=_ctx_for(t, root),
            )
            await asyncio.sleep(0.05)
            collector.cancel()

            body = _parse(result)
            assert body["wired"] == "chat"
            assert body["direction"] == "listen"
            # The target's listen edge is now set.
            assert "chat" in bob.listen_channels
            graph = t.get_graph(root.graph_id)
            assert "chat" in graph.listen_edges.get("bob", set())
            kinds = {ev.kind for ev in events}
            assert EventKind.TOPOLOGY_CHANGED in kinds
        finally:
            await t.shutdown()

    async def test_intra_graph_wire_send_adds_send_edge(self):
        t = await (
            TestTerrariumBuilder()
            .with_creature("root")
            .with_creature("bob")
            .with_channel("chat")
            .build()
        )
        t.get_creature("root").is_privileged = True
        try:
            root = t.get_creature("root")
            bob = t.get_creature("bob")
            tool = channel_mod.GroupChannelTool()
            result = await tool._execute(
                {
                    "action": "wire",
                    "channel": "chat",
                    "creature_id": "bob",
                    "direction": "send",
                },
                context=_ctx_for(t, root),
            )
            body = _parse(result)
            assert body["direction"] == "send"
            assert "chat" in bob.send_channels
            graph = t.get_graph(root.graph_id)
            assert "chat" in graph.send_edges.get("bob", set())
        finally:
            await t.shutdown()

    async def test_wire_refuses_missing_channel_with_hint(self):
        """Wiring an undeclared channel creates none and names both ways out."""
        t = await _privileged_pair()
        try:
            root = t.get_creature("root")
            bob = t.get_creature("bob")
            graph = t.get_graph(root.graph_id)
            channels_before = set(graph.channels)
            result = await channel_mod.GroupChannelTool()._execute(
                {
                    "action": "wire",
                    "channel": "to-bob",
                    "creature_id": "bob",
                    "direction": "listen",
                },
                context=_ctx_for(t, root),
            )
            assert "channel 'to-bob' does not exist" in result.error
            assert "group_channel(action='create', channel='to-bob')" in (result.error)
            assert "group_send(to='bob'" in result.error
            assert set(graph.channels) == channels_before
            assert "to-bob" not in bob.listen_channels
            assert "to-bob" not in graph.listen_edges.get("bob", set())

            # The suggested path works: create, then the same wire succeeds.
            created = await channel_mod.GroupChannelTool()._execute(
                {"action": "create", "channel": "to-bob"},
                context=_ctx_for(t, root),
            )
            assert created.error is None, created.error
            wired = await channel_mod.GroupChannelTool()._execute(
                {
                    "action": "wire",
                    "channel": "to-bob",
                    "creature_id": "bob",
                    "direction": "listen",
                },
                context=_ctx_for(t, root),
            )
            assert _parse(wired)["wired"] == "to-bob"
            assert "to-bob" in bob.listen_channels
        finally:
            await t.shutdown()

    async def test_cross_graph_wire_fails_closed(self):
        """A spawned child in another graph cannot be implicitly merged."""
        t = await (
            TestTerrariumBuilder()
            .with_creature("root")
            .with_creature("bob")
            .with_separate_graphs()
            .build()
        )
        t.get_creature("root").is_privileged = True
        t.get_creature("bob").parent_creature_id = "root"
        try:
            root = t.get_creature("root")
            bob = t.get_creature("bob")
            result = await channel_mod.GroupChannelTool()._execute(
                {
                    "action": "wire",
                    "channel": "bridge",
                    "creature_id": "bob",
                    "direction": "listen",
                },
                context=_ctx_for(t, root),
            )
            assert result.error is not None
            assert "not a creature in caller" in result.error
            assert root.graph_id != bob.graph_id
            assert len(t.list_graphs()) == 2
        finally:
            await t.shutdown()

    async def test_unwire_listen_removes_edge(self):
        t = await (
            TestTerrariumBuilder()
            .with_creature("root")
            .with_creature("bob")
            .with_channel("chat")
            .with_channel("ops")
            .with_connection("root", "bob", channel="chat")
            .with_connection("root", "bob", channel="ops")
            .build()
        )
        t.get_creature("root").is_privileged = True
        try:
            root = t.get_creature("root")
            bob = t.get_creature("bob")
            assert "chat" in bob.listen_channels
            tool = channel_mod.GroupChannelTool()
            result = await tool._execute(
                {
                    "action": "unwire",
                    "channel": "chat",
                    "creature_id": "bob",
                    "direction": "listen",
                },
                context=_ctx_for(t, root),
            )
            body = _parse(result)
            assert body["unwired"] == "chat"
            # Edge gone; second channel keeps the graph connected.
            assert "chat" not in bob.listen_channels
            assert body["delta_kind"] == "nothing"
            assert len(t.list_graphs()) == 1
        finally:
            await t.shutdown()

    async def test_unwire_only_bridge_splits_graph(self):
        """Unwiring the sole bridge channel auto-splits the graph into
        two connected components."""
        t = await (
            TestTerrariumBuilder()
            .with_creature("root")
            .with_creature("bob")
            .with_channel("chat")
            .with_connection("root", "bob", channel="chat")
            .build()
        )
        t.get_creature("root").is_privileged = True
        try:
            root = t.get_creature("root")
            assert len(t.list_graphs()) == 1
            tool = channel_mod.GroupChannelTool()
            result = await tool._execute(
                {
                    "action": "unwire",
                    "channel": "chat",
                    "creature_id": "bob",
                    "direction": "listen",
                },
                context=_ctx_for(t, root),
            )
            body = _parse(result)
            assert body["delta_kind"] == "split"
            # Graph fragmented: root and bob are now in separate graphs.
            assert t.get_creature("root").graph_id != t.get_creature("bob").graph_id
            assert len(t.list_graphs()) == 2
        finally:
            await t.shutdown()

    async def test_unwire_send_direction_removes_send_edge(self):
        t = await (
            TestTerrariumBuilder()
            .with_creature("root")
            .with_creature("bob")
            .with_channel("chat")
            .with_channel("ops")
            .with_connection("root", "bob", channel="chat")
            .with_connection("root", "bob", channel="ops")
            .build()
        )
        t.get_creature("root").is_privileged = True
        try:
            root = t.get_creature("root")
            assert "chat" in root.send_channels
            tool = channel_mod.GroupChannelTool()
            result = await tool._execute(
                {
                    "action": "unwire",
                    "channel": "chat",
                    "creature_id": "root",
                    "direction": "send",
                },
                context=_ctx_for(t, root),
            )
            body = _parse(result)
            assert body["unwired"] == "chat"
            assert "chat" not in root.send_channels
        finally:
            await t.shutdown()

    async def test_wire_both_directions_for_several_members(self):
        """One call gives every named member both edges and lists each one."""
        t = await (
            TestTerrariumBuilder()
            .with_creature("root")
            .with_creature("bob")
            .with_creature("eve")
            .with_channel("team")
            .build()
        )
        t.get_creature("root").is_privileged = True
        try:
            root = t.get_creature("root")
            result = await channel_mod.GroupChannelTool()._execute(
                {
                    "action": "wire",
                    "channel": "team",
                    "creature_ids": ["bob", "eve", "bob"],
                    "direction": "both",
                },
                context=_ctx_for(t, root),
            )
            body = _parse(result)
            assert body["wired"] == "team"
            assert [(e["creature_id"], e["direction"]) for e in body["edges"]] == [
                ("bob", "send"),
                ("bob", "listen"),
                ("eve", "send"),
                ("eve", "listen"),
            ]
            graph = t.get_graph(root.graph_id)
            for name in ("bob", "eve"):
                member = t.get_creature(name)
                assert member.listen_channels == ["team"]
                assert member.send_channels == ["team"]
                assert graph.listen_edges[name] == {"team"}
                assert graph.send_edges[name] == {"team"}
            assert "team" not in root.listen_channels
        finally:
            await t.shutdown()

    async def test_wire_several_members_changes_nothing_when_one_is_unknown(self):
        """A bad name is refused before any member is wired."""
        t = await (
            TestTerrariumBuilder()
            .with_creature("root")
            .with_creature("bob")
            .with_channel("team")
            .build()
        )
        t.get_creature("root").is_privileged = True
        try:
            root = t.get_creature("root")
            result = await channel_mod.GroupChannelTool()._execute(
                {
                    "action": "wire",
                    "channel": "team",
                    "creature_ids": ["bob", "nobody"],
                    "direction": "both",
                },
                context=_ctx_for(t, root),
            )
            assert result.error
            bob = t.get_creature("bob")
            assert bob.listen_channels == [] and bob.send_channels == []
        finally:
            await t.shutdown()

    async def test_unwire_both_directions_reports_each_edge(self):
        t = await (
            TestTerrariumBuilder()
            .with_creature("root")
            .with_creature("bob")
            .with_channel("chat")
            .with_channel("team")
            .with_connection("root", "bob", channel="chat")
            .build()
        )
        t.get_creature("root").is_privileged = True
        try:
            root = t.get_creature("root")
            bob = t.get_creature("bob")
            tool = channel_mod.GroupChannelTool()
            args = {"channel": "team", "creature_id": "bob", "direction": "both"}
            await tool._execute({"action": "wire", **args}, context=_ctx_for(t, root))
            assert "team" in bob.listen_channels and "team" in bob.send_channels
            result = await tool._execute(
                {"action": "unwire", **args}, context=_ctx_for(t, root)
            )
            body = _parse(result)
            assert body["unwired"] == "team"
            assert [(e["direction"], e["delta_kind"]) for e in body["edges"]] == [
                ("send", "nothing"),
                ("listen", "nothing"),
            ]
            assert "team" not in bob.listen_channels
            assert "team" not in bob.send_channels
            assert bob.listen_channels == ["chat"]
        finally:
            await t.shutdown()


class TestSpawnChildChannels:
    """``group_spawn_child(channels=[...])`` against a real engine."""

    def _stub_spawn(self, monkeypatch, engine, seen_at_delivery, spawner="root"):
        """Let the tool add a fake-agent child through the real engine."""

        deliver = lifecycle_mod._deliver_initial_task

        def record_then_deliver(caller, child, task):
            seen_at_delivery.append(
                (sorted(child.listen_channels), sorted(child.send_channels))
            )
            return deliver(caller, child, task)

        monkeypatch.setattr(lifecycle_mod, "_deliver_initial_task", record_then_deliver)
        real_add = engine.add_creature

        async def add_creature(_config, *, graph, parent_creature_id, **_kw):
            name = _kw.get("name") or "kid"
            return await real_add(
                Creature(
                    creature_id=name,
                    name=name,
                    agent=_FakeAgent(name=name),
                    config_snapshot=pack_agent_config(AgentConfig(name=name)),
                    build_pwd=".",
                ),
                graph=graph,
                parent_creature_id=parent_creature_id,
            )

        async def attach(*_args, **_kw):
            return None

        caller = engine.get_creature(spawner)
        monkeypatch.setattr(caller.agent, "config", AgentConfig(name=spawner))
        monkeypatch.setattr(engine, "add_creature", add_creature)
        monkeypatch.setattr(
            lifecycle_mod, "load_agent_config", lambda _ref: AgentConfig(name="kid")
        )
        monkeypatch.setattr(
            lifecycle_mod,
            "resolve_spawn_model",
            lambda loaded, llm, caller, **_kw: resolve_spawn_model(
                loaded, llm, None, **_kw
            ),
        )
        monkeypatch.setattr(lifecycle_mod.group_hooks, "attach_session_store", attach)

    async def test_child_is_wired_both_ways_before_its_task_arrives(self, monkeypatch):
        import asyncio

        t = await (
            TestTerrariumBuilder()
            .with_creature("root")
            .with_channel("team")
            .with_channel("ops")
            .build()
        )
        t.get_creature("root").is_privileged = True
        try:
            root = t.get_creature("root")
            seen: list = []
            self._stub_spawn(monkeypatch, t, seen)
            result = await lifecycle_mod.GroupSpawnChildTool()._execute(
                {"config_ref": "./kid", "task": "go", "channels": ["team", "ops"]},
                context=_ctx_for(t, root),
            )
            await asyncio.sleep(0.05)
            assert not result.error, result.error
            body = _parse(result)
            assert body["channels"] == ["team", "ops"]
            assert body["task_delivered"] is True
            assert seen == [(["ops", "team"], ["ops", "team"])]
            assert len(t.get_creature("kid").agent.processed_events) == 1
            graph = t.get_graph(root.graph_id)
            assert graph.listen_edges["kid"] == {"team", "ops"}
            assert graph.send_edges["kid"] == {"team", "ops"}
        finally:
            await t.shutdown()

    async def test_unknown_channel_is_refused_before_anything_is_spawned(
        self, monkeypatch
    ):
        t = await (
            TestTerrariumBuilder().with_creature("root").with_channel("team").build()
        )
        t.get_creature("root").is_privileged = True
        try:
            root = t.get_creature("root")
            self._stub_spawn(monkeypatch, t, [])
            result = await lifecycle_mod.GroupSpawnChildTool()._execute(
                {"config_ref": "./kid", "task": "go", "channels": ["team", "typo"]},
                context=_ctx_for(t, root),
            )
            assert "'typo' does not exist" in result.error
            assert [c.creature_id for c in t.list_creatures()] == ["root"]
        finally:
            await t.shutdown()


async def _family():
    """root (privileged) -> lead -> kid, plus a stranger and a shared channel."""
    t = await (
        TestTerrariumBuilder()
        .with_creature("root")
        .with_creature("lead")
        .with_creature("kid")
        .with_creature("stranger")
        .with_channel("shared")
        .with_connection("root", "stranger", channel="shared")
        .build()
    )
    t.get_creature("root").is_privileged = True
    for child, parent in (("lead", "root"), ("kid", "lead")):
        t.get_creature(child).parent_creature_id = parent
        t.get_graph(t.get_creature(child).graph_id).parent_links[child] = parent
    return t


class TestTeamAuthority:
    """A non-privileged creature runs its own descendants and nothing else."""

    async def _channel(self, t, caller, **args):
        return await channel_mod.GroupChannelTool()._execute(
            args, context=_ctx_for(t, t.get_creature(caller))
        )

    async def test_lead_wires_its_team_on_a_channel_it_created(self):
        t = await _family()
        try:
            created = await self._channel(t, "lead", action="create", channel="team")
            assert _parse(created)["created"] == "team"
            wired = await self._channel(
                t,
                "lead",
                action="wire",
                channel="team",
                creature_ids=["lead", "kid"],
                direction="both",
            )
            assert not wired.error, wired.error
            assert t.get_creature("kid").listen_channels == ["team"]
            assert t.get_creature("lead").send_channels == ["team"]
        finally:
            await t.shutdown()

    async def test_lead_cannot_wire_a_creature_outside_its_team(self):
        t = await _family()
        try:
            await self._channel(t, "lead", action="create", channel="team")
            for outsider in ("stranger", "root"):
                result = await self._channel(
                    t,
                    "lead",
                    action="wire",
                    channel="team",
                    creature_ids=["kid", outsider],
                    direction="listen",
                )
                assert "you can only wire yourself" in result.error
            assert t.get_creature("kid").listen_channels == []
            assert "team" not in t.get_creature("stranger").listen_channels
        finally:
            await t.shutdown()

    async def test_lead_cannot_reach_into_a_channel_of_another_branch(self):
        t = await _family()
        try:
            wired = await self._channel(
                t,
                "lead",
                action="wire",
                channel="shared",
                creature_id="kid",
                direction="both",
            )
            assert "belongs to ['root', 'stranger']" in wired.error
            deleted = await self._channel(t, "lead", action="delete", channel="shared")
            assert "cannot delete 'shared'" in deleted.error
            graph = t.get_graph(t.get_creature("root").graph_id)
            assert "shared" in graph.channels
            assert t.get_creature("kid").send_channels == []
        finally:
            await t.shutdown()

    async def test_lead_extends_a_channel_it_is_on_to_its_team(self):
        t = await _family()
        try:
            await self._channel(
                t,
                "root",
                action="wire",
                channel="shared",
                creature_id="lead",
                direction="listen",
            )
            wired = await self._channel(
                t,
                "lead",
                action="wire",
                channel="shared",
                creature_id="kid",
                direction="listen",
            )
            assert not wired.error, wired.error
            assert t.get_creature("kid").listen_channels == ["shared"]
        finally:
            await t.shutdown()

    async def test_lead_deletes_a_channel_only_its_team_uses(self):
        t = await _family()
        try:
            await self._channel(t, "lead", action="create", channel="team")
            await self._channel(
                t,
                "lead",
                action="wire",
                channel="team",
                creature_id="kid",
                direction="both",
            )
            deleted = await self._channel(t, "lead", action="delete", channel="team")
            assert _parse(deleted)["deleted"] == "team"
            assert t.get_creature("kid").listen_channels == []
        finally:
            await t.shutdown()

    async def test_lead_removes_and_stops_only_its_own_descendants(self):
        t = await _family()
        try:
            lead = _ctx_for(t, t.get_creature("lead"))
            remove = lifecycle_mod.GroupRemoveNodeTool()
            stop = lifecycle_mod.GroupStopNodeTool()
            for tool, verb in ((remove, "remove"), (stop, "stop")):
                refused = await tool._execute({"creature_id": "stranger"}, context=lead)
                assert f"you can only {verb} creatures you spawned" in refused.error
            removed = await remove._execute({"creature_id": "kid"}, context=lead)
            assert _parse(removed)["removed"] == "kid"
            assert {c.creature_id for c in t.list_creatures()} == {
                "root",
                "lead",
                "stranger",
            }
        finally:
            await t.shutdown()

    async def test_a_member_with_children_is_not_removed_from_under_them(self):
        """root's child ``lead`` still parents ``kid``; a non-privileged
        grandparent must clear the children first."""
        t = await _family()
        try:
            root = t.get_creature("root")
            root.is_privileged = False
            result = await lifecycle_mod.GroupRemoveNodeTool()._execute(
                {"creature_id": "lead"}, context=_ctx_for(t, root)
            )
            assert "still has children ['kid']" in result.error
            assert len(t.list_graphs()) == 1
            assert "lead" in {c.creature_id for c in t.list_creatures()}
        finally:
            await t.shutdown()

    async def test_group_send_runs_along_the_parent_line_only(self):
        t = await _family()
        try:
            send = send_mod.GroupSendTool()

            async def say(sender, to):
                return await send._execute(
                    {"to": to, "message": "hi"},
                    context=_ctx_for(t, t.get_creature(sender)),
                )

            for creature in t.list_creatures():
                await creature.agent.start()
            assert not (await say("kid", "lead")).error
            assert not (await say("lead", "kid")).error
            assert not (await say("kid", "root")).error
            refused = await say("kid", "stranger")
            assert "'stranger' is none of these" in refused.error
            refused = await say("stranger", "kid")
            assert "'kid' is none of these" in refused.error
        finally:
            await t.shutdown()

    async def test_a_non_privileged_creature_spawns_a_child_of_its_own(
        self, monkeypatch
    ):
        t = await _family()
        try:
            lead = t.get_creature("lead")
            TestSpawnChildChannels()._stub_spawn(monkeypatch, t, [], spawner="lead")
            await self._channel(t, "lead", action="create", channel="team")
            refused = await lifecycle_mod.GroupSpawnChildTool()._execute(
                {"config_ref": "./kid", "channels": ["shared"]},
                context=_ctx_for(t, lead),
            )
            assert "belongs to ['root', 'stranger']" in refused.error
            result = await lifecycle_mod.GroupSpawnChildTool()._execute(
                {"config_ref": "./kid", "name": "kid2", "channels": ["team"]},
                context=_ctx_for(t, lead),
            )
            assert not result.error, result.error
            child = t.get_creature(_parse(result)["creature_id"])
            assert child.parent_creature_id == "lead"
            assert child.is_privileged is False
            assert child.listen_channels == ["team"]
        finally:
            await t.shutdown()


# ---------------------------------------------------------------------------
# tool metadata + error propagation (covers the property bodies)
# ---------------------------------------------------------------------------


class TestSendToolMetadata:
    def test_group_send_metadata(self):
        tool = send_mod.GroupSendTool()
        assert tool.tool_name == "group_send"
        assert tool.description
        assert tool.execution_mode.name == "DIRECT"
        assert "to" in tool.get_parameters_schema()["properties"]

    def test_send_channel_metadata(self):
        tool = send_mod.SendChannelTool()
        assert tool.tool_name == "send_channel"
        assert tool.description
        assert tool.execution_mode.name == "DIRECT"
        assert "channel" in tool.get_parameters_schema()["properties"]

    async def test_send_channel_propagates_resolution_error(self):
        """A ToolContext with no environment yields a clean error, not a
        crash — exercises the ``resolve_or_error`` error arm."""
        tool = send_mod.SendChannelTool()
        result = await tool._execute({"channel": "chat", "message": "m"}, context=None)
        assert result.error
        assert "environment" in result.error

    async def test_group_send_propagates_resolution_error(self):
        tool = send_mod.GroupSendTool()
        result = await tool._execute({"to": "x", "message": "m"}, context=None)
        assert result.error


class TestSendChannelBehaviour:
    async def test_send_channel_delivers_to_live_registry(self):
        """A privileged sender wired on a channel writes to the live
        registry — the message lands in channel history."""
        t = await (
            TestTerrariumBuilder()
            .with_creature("root")
            .with_creature("bob")
            .with_channel("chat")
            .with_connection("root", "bob", channel="chat")
            .build()
        )
        t.get_creature("root").is_privileged = True
        try:
            root = t.get_creature("root")
            tool = send_mod.SendChannelTool()
            result = await tool._execute(
                {"channel": "chat", "message": "broadcast me"},
                context=_ctx_for(t, root),
            )
            body = json.loads(result.output)
            assert body["channel"] == "chat"
            env = t._environments[root.graph_id]
            ch = env.shared_channels.get("chat")
            assert any(m.content == "broadcast me" for m in ch.history)
        finally:
            await t.shutdown()

    async def test_send_channel_rejects_unwired_sender(self):
        """A creature not wired as sender cannot broadcast — gets a
        hint instead of silently dropping the message."""
        t = await (
            TestTerrariumBuilder().with_creature("root").with_channel("chat").build()
        )
        t.get_creature("root").is_privileged = True
        try:
            root = t.get_creature("root")
            tool = send_mod.SendChannelTool()
            result = await tool._execute(
                {"channel": "chat", "message": "m"},
                context=_ctx_for(t, root),
            )
            assert result.error
            assert "not wired as sender" in result.error
        finally:
            await t.shutdown()
