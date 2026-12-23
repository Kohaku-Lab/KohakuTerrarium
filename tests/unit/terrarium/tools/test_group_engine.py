"""Behaviour tests for the ``group_*`` tool surface, driven against a
*real* :class:`Terrarium` engine via ``TestTerrariumBuilder``:

- every creature has the group tools, the spawn tool only while it may spawn;
- ``group_channel`` mutations keep the graph a connected component;
- ``group_status`` reports the caller's true group membership;
- ``group_channel(action='wire')`` cross-graph merges the two graphs;
- ``group_channel(action='unwire')`` of the only bridge auto-splits;
- exact ``EngineEvent`` kinds are emitted per mutation.
"""

import asyncio
import json
from pathlib import Path
from types import SimpleNamespace

from kohakuterrarium.builtins.tool_catalog import get_builtin_tool
from kohakuterrarium.core.channel import ChannelMessage, short_id
from kohakuterrarium.core.registry import Registry
from kohakuterrarium.modules.tool.base import ToolContext
from kohakuterrarium.terrarium.tools import group as tg
from kohakuterrarium.terrarium.tools import channel as channel_mod
from kohakuterrarium.terrarium.tools import send as send_mod
from kohakuterrarium.terrarium.tools import spawn as spawn_mod
from kohakuterrarium.terrarium.tools import status as status_mod
from kohakuterrarium.terrarium.events import EventKind
from kohakuterrarium.core.config.serde import pack_agent_config
from kohakuterrarium.core.config.types import AgentConfig, SpawnConfig
from kohakuterrarium.terrarium.child_model import resolve_spawn_model
from kohakuterrarium.terrarium.creature.host import Creature
from kohakuterrarium.testing.terrarium import TestTerrariumBuilder, _FakeAgent
from tests.unit.terrarium.tools.team import family


class _RegistryAgent:
    """Minimal agent-like with a real :class:`Registry`."""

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


def _host(privileged=False, limit=None):
    return SimpleNamespace(
        agent=_RegistryAgent(),
        is_privileged=privileged,
        generation=1,
        spawn=SpawnConfig(limit=limit),
    )


class TestToolRegistration:
    def test_every_creature_gets_every_group_tool(self):
        for host in (_host(privileged=True), _host()):
            tg.sync_group_tools(host)
            assert set(host.agent.registry.list_tools()) == set(tg.GROUP_TOOL_NAMES)

    def test_the_spawn_tool_follows_the_limit(self):
        host = _host(limit=0)
        tg.sync_group_tools(host)
        names = set(host.agent.registry.list_tools())
        assert set(tg.GROUP_TOOL_NAMES) - names == {"group_add_node"}
        host.spawn = SpawnConfig(limit=1)
        tg.sync_group_tools(host)
        assert host.agent.registry.get_tool("group_add_node") is not None
        host.spawn = SpawnConfig(limit=0)
        tg.sync_group_tools(host)
        assert host.agent.registry.get_tool("group_add_node") is None
        host.is_privileged = True
        tg.sync_group_tools(host)
        assert host.agent.registry.get_tool("group_add_node") is not None

    def test_the_prompt_is_rebuilt_only_when_the_tools_change(self):
        host = _host()
        rebuilt = []
        host.agent.refresh_system_prompt = lambda: rebuilt.append(1)
        tg.sync_group_tools(host)
        tg.sync_group_tools(host)
        assert rebuilt == [1]
        host.spawn = SpawnConfig(limit=0)
        tg.sync_group_tools(host)
        tg.sync_group_tools(host)
        assert rebuilt == [1, 1]

    def test_a_tool_the_agent_already_has_is_kept(self):
        host = _host()
        pre = get_builtin_tool("send_channel")
        host.agent.registry.register_tool(pre)
        tg.sync_group_tools(host)
        assert host.agent.registry.get_tool("send_channel") is pre

    def test_the_merged_tools_former_name_still_resolves(self):
        assert get_builtin_tool("group_spawn_child").tool_name == "group_add_node"
        assert get_builtin_tool("group_kill_node").tool_name == "group_control_node"

    def test_register_named_noop_without_registry(self):
        """A bare object with no ``registry`` is silently skipped."""

        class _Bare:
            registry = None
            executor = None

        # Must not raise.
        tg._register_named(_Bare(), tg.GROUP_TOOL_NAMES)

    def test_register_named_noop_when_register_not_callable(self):
        class _Reg:
            register_tool = "not callable"

        class _Agent:
            registry = _Reg()
            executor = None

        tg._register_named(_Agent(), tg.GROUP_TOOL_NAMES)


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
            head, members = result.output.split("\n\n")[:2]
            assert head == (
                f"Group {root.graph_id}. You are root (privileged). "
                "Creatures below you: 0."
            )
            # Both creatures share the graph → both in the snapshot.
            assert members.splitlines()[0] == "## Members (2)"
            assert "- root (you): idle, privileged" in members
            assert "- bob: idle" in members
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
            members = result.output.split("\n\n")[1]
            assert "- bob: idle, child of you" in members
            assert "- root (you): idle, privileged\n" in members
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
            # connect("root", "bob") → root sends, bob listens.
            assert "## Channels (1)\n- chat: root → bob" in result.output
        finally:
            await t.shutdown()

    async def test_any_member_sees_the_group_but_only_its_own_messages(self):
        t = await family()
        try:
            env = t._environments[t.get_creature("root").graph_id]
            await env.shared_channels.get("shared").send(
                ChannelMessage(sender="root", content="hello all")
            )
            await t.add_channel(
                t.get_creature("lead").graph_id, "team", creator="lead", closed=True
            )
            t.get_graph(t.get_creature("lead").graph_id).max_creatures = 9
            t.get_creature("kid").spawn = SpawnConfig(limit=0)

            async def status(name):
                result = await status_mod.GroupStatusTool()._execute(
                    {"include_history": True}, context=_ctx_for(t, t.get_creature(name))
                )
                return result.output

            seen = await status("lead")
            assert "Creatures below you: 1 of 16. Group: 6 of 9." in seen
            assert "- lead (you): idle, child of root, at most 16 below it" in (
                seen.replace("not_started", "idle")
            )
            assert "child of you, cannot spawn" in seen
            assert "- team (closed, made by lead): (none) → (none)" in seen
            assert "- shared: root → " in seen
            assert "hello all" not in seen
            assert "hello all" in await status("stranger")
        finally:
            await t.shutdown()

    async def test_a_creature_that_may_not_spawn_gets_no_list_of_configs(self):
        t = await family()
        try:
            for left, listed in ((1, True), (0, False)):
                t.get_creature("kid").spawn = SpawnConfig(limit=left)
                result = await status_mod.GroupStatusTool()._execute(
                    {}, context=_ctx_for(t, t.get_creature("kid"))
                )
                assert ("## Spawnable" in result.output) is listed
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
            wiring = result.output.split("## Output wiring (1)\n")[1]
            assert wiring.startswith("- root → bob (with content) [wire_bob_")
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
            env = t._environments[root.graph_id]
            ch = env.shared_channels.get("chat")
            said = ChannelMessage(sender="root", content="你好，世界")
            await ch.send(said)
            tool = status_mod.GroupStatusTool()
            result = await tool._execute(
                {"include_history": True, "history_limit": 5},
                context=_ctx_for(t, root),
            )
            # The model reads the raw text, so it must not be \u-escaped.
            line = f"[root #{short_id(said.message_id)}] 你好，世界"
            assert f"### chat (last 1 of 1)\n{line}" in result.output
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
    """``group_add_node(channels=[...])`` against a real engine."""

    def _stub_spawn(self, monkeypatch, engine, seen_at_delivery, spawner="root"):
        """Let the tool add a fake-agent child through the real engine."""

        deliver = spawn_mod.deliver_direct

        def record_then_deliver(caller, child, task, kind):
            seen_at_delivery.append(
                (sorted(child.listen_channels), sorted(child.send_channels))
            )
            return deliver(caller, child, task, kind)

        monkeypatch.setattr(spawn_mod, "deliver_direct", record_then_deliver)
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
                is_privileged=_kw["is_privileged"],
                spawn_limit=_kw["spawn_limit"],
                _admit=_kw["_admit"],
            )

        async def attach(*_args, **_kw):
            return None

        caller = engine.get_creature(spawner)
        monkeypatch.setattr(caller.agent, "config", AgentConfig(name=spawner))
        monkeypatch.setattr(engine, "add_creature", add_creature)
        monkeypatch.setattr(
            spawn_mod, "load_agent_config", lambda _ref: AgentConfig(name="kid")
        )
        monkeypatch.setattr(
            spawn_mod,
            "resolve_spawn_model",
            lambda loaded, llm, caller, **_kw: resolve_spawn_model(
                loaded, llm, None, **_kw
            ),
        )
        monkeypatch.setattr(spawn_mod.group_hooks, "attach_session_store", attach)

    async def test_child_is_wired_both_ways_before_its_task_arrives(self, monkeypatch):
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
            result = await spawn_mod.GroupAddNodeTool()._execute(
                {"config_path": "./kid", "task": "go", "channels": ["team", "ops"]},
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
            result = await spawn_mod.GroupAddNodeTool()._execute(
                {"config_path": "./kid", "task": "go", "channels": ["team", "typo"]},
                context=_ctx_for(t, root),
            )
            assert "'typo' does not exist" in result.error
            assert [c.creature_id for c in t.list_creatures()] == ["root"]
        finally:
            await t.shutdown()


class TestTeamSpawning:
    """A creature grows its own team as far as there is room."""

    async def test_group_send_runs_along_the_parent_line_only(self):
        t = await family()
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

    async def _spawn(self, t, caller, **args):
        result = await spawn_mod.GroupAddNodeTool()._execute(
            {"config_path": "./kid", **args},
            context=_ctx_for(t, t.get_creature(caller)),
        )
        return (None, result.error) if result.error else (_parse(result), None)

    async def test_a_child_joins_open_channels_and_has_half_the_room(self, monkeypatch):
        t = await family()
        try:
            TestSpawnChildChannels()._stub_spawn(monkeypatch, t, [], spawner="lead")
            graph_id = t.get_creature("root").graph_id
            await t.add_channel(graph_id, "secret", creator="root", closed=True)
            _, error = await self._spawn(t, "lead", channels=["secret"])
            assert "Channel `secret` is closed. Ask `root`" in error
            body, error = await self._spawn(t, "lead", name="kid2", channels=["shared"])
            assert error is None
            assert body["spawn_limit"] == 8
            assert body["team_size"] == "2 of 16"
            child = t.get_creature("kid2")
            assert child.parent_creature_id == "lead"
            assert child.is_privileged is False
            assert child.listen_channels == ["shared"]
        finally:
            await t.shutdown()

    async def test_a_child_gets_what_was_asked_or_the_most_it_may(self, monkeypatch):
        t = await family()
        try:
            TestSpawnChildChannels()._stub_spawn(monkeypatch, t, [], spawner="lead")
            for bad in (-1, "many"):
                _, error = await self._spawn(t, "lead", name="x", spawn_limit=bad)
                assert "whole number" in error
            made = [
                (await self._spawn(t, "lead", name=f"n{asked}", spawn_limit=asked))[0]
                for asked in (0, 3, 99)
            ]
            assert [body["spawn_limit"] for body in made] == [0, 3, 8]
            _, error = await self._spawn(t, "n0", name="more")
            assert "Ask `lead` or the user" in error
        finally:
            await t.shutdown()

    async def test_the_line_and_the_group_have_a_maximum(self, monkeypatch):
        t = await family()
        try:
            TestSpawnChildChannels()._stub_spawn(monkeypatch, t, [], spawner="lead")
            root = t.get_creature("root")
            t.get_creature("lead").spawn = SpawnConfig(limit=2)
            assert (await self._spawn(t, "lead", name="a"))[1] is None
            _, error = await self._spawn(t, "lead", name="b")
            assert error.startswith("You have 2 of 2 creatures below you: remove")
            await t.remove_creature("a")
            graph = t.get_graph(root.graph_id)
            graph.max_creatures = len(graph.creature_ids)
            _, error = await self._spawn(t, "lead", name="b")
            assert error.startswith("The group has 6 of 6 creatures: remove")
            graph.max_creatures += 1
            assert (await self._spawn(t, "lead", name="b"))[1] is None
        finally:
            await t.shutdown()

    async def test_spawns_at_once_cannot_pass_the_maximum(self, monkeypatch):
        """All see room when they start; the insertion decides."""
        t = await family()
        try:
            TestSpawnChildChannels()._stub_spawn(monkeypatch, t, [], spawner="lead")
            t.get_creature("lead").spawn = SpawnConfig(limit=3)
            results = await asyncio.gather(
                *(self._spawn(t, "lead", name=f"n{i}") for i in range(5))
            )
            errors = [error for _, error in results if error]
            assert len(errors) == 3
            assert all("3 of 3 creatures" in error for error in errors)
            line = [c for c in t.list_creatures() if c.name.startswith("n")]
            assert len(line) == 2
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
        try:
            root = t.get_creature("root")
            tool = send_mod.SendChannelTool()
            result = await tool._execute(
                {"channel": "chat", "message": "m"},
                context=_ctx_for(t, root),
            )
            assert result.error
            assert "not wired as sender" in result.error
            chat = t._environments[root.graph_id].shared_channels.get("chat")
            assert not chat.history

            # A privileged one needs no wire, and the send gives it none.
            root.is_privileged = True
            result = await tool._execute(
                {"channel": "chat", "message": "m"},
                context=_ctx_for(t, root),
            )
            assert result.error is None
            assert [m.content for m in chat.history] == ["m"]
            graph = t.get_graph(root.graph_id)
            assert not graph.send_edges["root"] and not graph.listen_edges["root"]
        finally:
            await t.shutdown()
