"""Unit tests for :mod:`kohakuterrarium.terrarium.service.service`.

Exercise the LocalTerrariumService Protocol surface against a real
Terrarium engine populated with ``_FakeAgent`` creatures via
``TestTerrariumBuilder``. No LLM is involved.
"""

import asyncio
import io
import json
import sys
import threading

import pytest

from kohakuterrarium.builtins.inputs.none import NoneInput
from kohakuterrarium.modules.subagent.config import SubAgentConfig
from kohakuterrarium.modules.tool.base import BaseTool, ToolResult
from kohakuterrarium.testing.llm import ScriptedLLM
from kohakuterrarium.terrarium.engine.engine import Terrarium
from kohakuterrarium.terrarium.events import EventFilter, EventKind
from kohakuterrarium.terrarium.service.service import (
    CreatureInfo,
    LocalTerrariumService,
    TerrariumService,
    creature_to_info,
)
from kohakuterrarium.testing.terrarium import _FakeAgent, TestTerrariumBuilder

# ── helpers ───────────────────────────────────────────────────────


async def _make_service():
    """Build a Terrarium with alice/bob in one graph + a 'chat' channel."""
    engine = await (
        TestTerrariumBuilder()
        .with_creature("alice", responses=["hello!"])
        .with_creature("bob")
        .with_channel("chat")
        .with_connection("alice", "bob", channel="chat")
        .build()
    )
    return LocalTerrariumService(engine)


async def _make_empty_service():
    """Service backed by an empty engine."""
    engine = await TestTerrariumBuilder().build()
    return LocalTerrariumService(engine)


# ── CreatureInfo / creature_to_info ─────────────────────────────


class TestCreatureInfoDataclass:
    def test_frozen(self):
        info = CreatureInfo(
            creature_id="c",
            name="n",
            graph_id="g",
            is_running=True,
            is_privileged=False,
            parent_creature_id=None,
            listen_channels=(),
            send_channels=(),
        )
        with pytest.raises(Exception):
            info.creature_id = "x"  # type: ignore


class TestCreatureToInfo:
    async def test_snapshot_matches_live(self):
        svc = await _make_service()
        try:
            engine_creature = svc.engine.get_creature("alice")
            info = creature_to_info(engine_creature)
            assert info.creature_id == "alice"
            assert info.is_running is True
        finally:
            await svc.shutdown()

    async def test_snapshot_preserves_distinct_config_name_alias(self):
        svc = await _make_service()
        try:
            engine_creature = svc.engine.get_creature("alice")
            engine_creature.name = "display-alice"
            info = creature_to_info(engine_creature)
            assert info.name == "display-alice"
            assert info.config_name == "alice"
        finally:
            await svc.shutdown()


# ── Protocol surface conformance ────────────────────────────────


class TestProtocol:
    async def test_is_runtime_checkable(self):
        svc = await _make_service()
        try:
            assert isinstance(svc, TerrariumService)
        finally:
            await svc.shutdown()


# ── Reads ────────────────────────────────────────────────────────


class TestReadOperations:
    async def test_list_jobs_serializes_real_running_tool_then_clears(self, tmp_path):
        class GatedTool(BaseTool):
            tool_name = "gated"
            description = "Synthetic gated tool"

            async def _execute(self, args, **kwargs):
                entered.set()
                await release.wait()
                return ToolResult(output="finished")

        entered, release = asyncio.Event(), asyncio.Event()
        config = tmp_path / "config.yaml"
        config.write_text("name: jobs\ninput: {type: none}\noutput: {type: none}\n")
        async with Terrarium() as engine:
            creature = await engine.add_creature(
                str(config),
                llm=ScriptedLLM(["unused"]),
                tools=[GatedTool()],
                session=False,
                io="headless",
            )
            service = LocalTerrariumService(engine)
            executor = creature.agent.executor
            job_id = await executor.submit("gated", {}, is_direct=True)
            try:
                await asyncio.wait_for(entered.wait(), timeout=2)
                jobs = await service.list_jobs(creature.creature_id)
                assert json.loads(json.dumps(jobs)) == jobs
                assert len(jobs) == 1
                assert jobs[0]["job_id"] == job_id
                assert jobs[0]["job_type"] == "tool"
                assert jobs[0]["type_name"] == "gated"
                assert jobs[0]["state"] == "running"
                assert jobs[0]["end_time"] is None
                assert (
                    jobs[0]["start_time"]
                    == executor.get_status(job_id).start_time.isoformat()
                )
                assert jobs[0]["duration"] >= 0
            finally:
                release.set()
                result = await executor.wait_for(job_id, timeout=2)
            assert result.output == "finished"
            assert await service.list_jobs(creature.creature_id) == []

    async def test_list_jobs_names_a_running_subagent_once(self, tmp_path):
        class GatedLLM(ScriptedLLM):
            async def chat(self, messages, **kwargs):
                entered.set()
                await release.wait()
                yield "seen"

        entered, release = asyncio.Event(), asyncio.Event()
        config = tmp_path / "config.yaml"
        config.write_text("name: jobs\ninput: {type: none}\noutput: {type: none}\n")
        async with Terrarium() as engine:
            creature = await engine.add_creature(
                str(config), llm=GatedLLM(), session=False, io="headless"
            )
            creature.agent.add_subagent(
                SubAgentConfig(name="viewer", description="Looks.", tools=[])
            )
            manager = creature.agent.subagent_manager
            job_id = await manager.spawn("viewer", "look")
            try:
                await asyncio.wait_for(entered.wait(), timeout=5)
                jobs = await LocalTerrariumService(engine).list_jobs(
                    creature.creature_id
                )
                assert [(j["job_id"], j["job_type"]) for j in jobs] == [
                    (job_id, "subagent")
                ]
            finally:
                release.set()
                await manager.wait_for(job_id, timeout=5)

    async def test_node_id_default(self):
        svc = await _make_empty_service()
        try:
            assert svc.node_id == "_host"
        finally:
            await svc.shutdown()

    async def test_node_id_custom(self):
        engine = await TestTerrariumBuilder().build()
        svc = LocalTerrariumService(engine, node_id="worker-1")
        try:
            assert svc.node_id == "worker-1"
        finally:
            await svc.shutdown()

    async def test_engine_property(self):
        engine = await TestTerrariumBuilder().build()
        svc = LocalTerrariumService(engine)
        try:
            # The property exposes the exact engine the service wraps.
            assert svc.engine is engine
        finally:
            await svc.shutdown()

    async def test_list_creatures(self):
        svc = await _make_service()
        try:
            out = await svc.list_creatures()
            assert len(out) == 2
            names = {c.name for c in out}
            assert names == {"alice", "bob"}
        finally:
            await svc.shutdown()

    async def test_get_creature_info(self):
        svc = await _make_service()
        try:
            info = await svc.get_creature_info("alice")
            assert info is not None
            assert info.creature_id == "alice"
        finally:
            await svc.shutdown()

    async def test_get_creature_info_missing(self):
        svc = await _make_service()
        try:
            assert await svc.get_creature_info("ghost") is None
        finally:
            await svc.shutdown()

    async def test_list_graphs(self):
        svc = await _make_service()
        try:
            graphs = await svc.list_graphs()
            assert len(graphs) == 1
        finally:
            await svc.shutdown()

    async def test_get_graph(self):
        svc = await _make_service()
        try:
            graphs = await svc.list_graphs()
            g = await svc.get_graph(graphs[0].graph_id)
            # get_graph returns the same graph list_graphs reported, with
            # both creatures as members.
            assert g.graph_id == graphs[0].graph_id
            assert g.creature_ids == {"alice", "bob"}
        finally:
            await svc.shutdown()

    async def test_get_graph_missing(self):
        svc = await _make_empty_service()
        try:
            assert await svc.get_graph("nope") is None
        finally:
            await svc.shutdown()

    async def test_list_channels(self):
        svc = await _make_service()
        try:
            graphs = await svc.list_graphs()
            channels = await svc.list_channels(graphs[0].graph_id)
            names = {c.name for c in channels}
            assert "chat" in names
        finally:
            await svc.shutdown()

    async def test_list_channels_missing_graph_returns_empty(self):
        svc = await _make_empty_service()
        try:
            assert await svc.list_channels("ghost") == ()
        finally:
            await svc.shutdown()

    async def test_creature_status(self):
        svc = await _make_service()
        try:
            status = await svc.creature_status("alice")
            # creature_status mirrors Creature.get_status for that creature.
            assert status == svc.engine.get_creature("alice").get_status()
            assert status["creature_id"] == "alice"
        finally:
            await svc.shutdown()

    async def test_creature_status_missing(self):
        svc = await _make_service()
        try:
            assert await svc.creature_status("ghost") is None
        finally:
            await svc.shutdown()

    async def test_status_snapshot(self):
        svc = await _make_service()
        try:
            status = await svc.status_snapshot()
            # Roll-up lists every creature plus graph membership.
            assert status["running"] is True
            assert set(status["creatures"]) == {"alice", "bob"}
            assert len(status["graphs"]) == 1
            graph_entry = next(iter(status["graphs"].values()))
            assert graph_entry["creature_ids"] == ["alice", "bob"]
        finally:
            await svc.shutdown()


# ── Lifecycle ────────────────────────────────────────────────────


class TestLifecycle:
    async def test_add_creature_wrong_node_raises(self):
        svc = await _make_empty_service()
        try:
            with pytest.raises(ValueError, match="mismatches"):
                await svc.add_creature(None, on_node="other")
        finally:
            await svc.shutdown()

    async def test_add_creature_never_boots_the_config_input(
        self, tmp_path, monkeypatch
    ):
        console = io.StringIO("typed at the server console\n")
        monkeypatch.setattr(sys, "stdin", console)
        config = tmp_path / "config.yaml"
        config.write_text("name: tty\ninput: {type: cli}\noutput: {type: none}\n")
        async with Terrarium() as engine:
            svc = LocalTerrariumService(engine)
            info = await svc.add_creature(str(config), llm=ScriptedLLM(["unused"]))
            creature = engine.get_creature(info.creature_id)
            assert type(creature.agent.input) is NoneInput
            await asyncio.sleep(0.2)
            assert console.read() == "typed at the server console\n"

    async def test_add_creature_enroll_flag(self, tmp_path):
        config = tmp_path / "config.yaml"
        config.write_text("name: solo\ninput: {type: none}\noutput: {type: none}\n")
        async with Terrarium() as engine:
            svc = LocalTerrariumService(engine)
            info = await svc.add_creature(
                str(config), llm=ScriptedLLM(["unused"]), name="one"
            )
            gid = info.graph_id
            graph = engine.get_graph(gid)
            await svc.add_creature(
                str(config), graph_id=gid, llm=ScriptedLLM(["unused"]), name="two"
            )
            assert graph.member_groups == {}
            await svc.add_creature(
                str(config),
                graph_id=gid,
                llm=ScriptedLLM(["unused"]),
                name="three",
                enroll=True,
            )
            keys = set(graph.member_groups.values())
            assert len(keys) == 1
            assert set(graph.member_groups) == graph.creature_ids

    async def test_remove_creature(self):
        svc = await _make_service()
        try:
            await svc.remove_creature("alice")
            assert await svc.get_creature_info("alice") is None
        finally:
            await svc.shutdown()

    async def test_start_stop_creature(self):
        svc = await _make_service()
        try:
            await svc.stop_creature("alice")
            assert (await svc.get_creature_info("alice")).is_running is False
            await svc.start_creature("alice")
            assert (await svc.get_creature_info("alice")).is_running is True
        finally:
            await svc.shutdown()


# ── Channel ops ──────────────────────────────────────────────────


class TestChannelOps:
    async def test_add_channel(self):
        svc = await _make_service()
        try:
            graphs = await svc.list_graphs()
            ch = await svc.add_channel(graphs[0].graph_id, "extra", "x")
            assert ch.name == "extra"
            channels = await svc.list_channels(graphs[0].graph_id)
            assert "extra" in {c.name for c in channels}
        finally:
            await svc.shutdown()

    async def test_remove_channel(self):
        svc = await _make_service()
        try:
            graphs = await svc.list_graphs()
            await svc.add_channel(graphs[0].graph_id, "extra")
            delta = await svc.remove_channel(graphs[0].graph_id, "extra")
            # "extra" had no listeners/senders → removal can't split.
            assert delta.kind == "nothing"
            channels = await svc.list_channels(graphs[0].graph_id)
            assert "extra" not in {c.name for c in channels}
        finally:
            await svc.shutdown()


# ── Connect / disconnect ─────────────────────────────────────────


class TestConnectDisconnect:
    async def test_connect_returns_result(self):
        svc = await _make_service()
        try:
            # Add a new creature carol that's in the same graph.
            engine = svc.engine
            from kohakuterrarium.terrarium.creature.host import Creature
            from kohakuterrarium.testing.terrarium import _FakeAgent

            graphs = await svc.list_graphs()
            agent = _FakeAgent(name="carol")
            creature = Creature(creature_id="carol", name="carol", agent=agent)
            await engine.add_creature(creature, graph=graphs[0].graph_id)
            result = await svc.connect("alice", "carol", channel="newch")
            assert result.channel == "newch"
            # Both already share a graph → no merge; edges are recorded.
            assert result.delta_kind == "nothing"
            graph = engine.get_graph(graphs[0].graph_id)
            assert "newch" in graph.send_edges["alice"]
            assert "newch" in graph.listen_edges["carol"]
        finally:
            await svc.shutdown()

    async def test_disconnect(self):
        svc = await _make_service()
        try:
            result = await svc.disconnect("alice", "bob", channel="chat")
            # "chat" was the only bridge → the graph splits and the
            # disconnected channel is reported back.
            assert "chat" in result.channels
            assert result.delta_kind == "split"
            assert (
                svc.engine.get_creature("alice").graph_id
                != svc.engine.get_creature("bob").graph_id
            )
        finally:
            await svc.shutdown()


# ── Per-creature reads ───────────────────────────────────────────


class TestPerCreatureReads:
    async def test_inject_input(self):
        svc = await _make_service()
        try:
            await svc.inject_input("alice", "hello")
            agent = svc.engine.get_creature("alice").agent
            assert agent.injected
        finally:
            await svc.shutdown()

    async def test_user_input_to_a_stopped_creature_starts_it_first(self):
        svc = await _make_service()
        try:
            alice = svc.engine.get_creature("alice")
            seen_running: list[bool] = []
            inject = alice.agent.inject_input

            async def recording_inject(message, *, source="chat"):
                seen_running.append(alice.is_running)
                await inject(message, source=source)

            alice.agent.inject_input = recording_inject
            await svc.stop_creature("alice")
            reply = [chunk async for chunk in svc.chat("alice", "wake up")]
            assert reply == ["hello!"]
            assert alice.agent.start_calls == 2
            await svc.stop_creature("alice")
            await svc.inject_input("alice", "and again")
            assert alice.agent.start_calls == 3
            await svc.inject_input("alice", "still running")
            assert alice.agent.start_calls == 3
            assert seen_running == [True, True, True]
            assert [m for m, _ in alice.agent.injected] == [
                "wake up",
                "and again",
                "still running",
            ]
            with pytest.raises(KeyError):
                svc.chat("nobody", "hi")
        finally:
            await svc.shutdown()


# ── shutdown ─────────────────────────────────────────────────────


class TestShutdown:
    async def test_shutdown_stops_all(self):
        svc = await _make_service()
        await svc.shutdown()
        # After shutdown, creatures are stopped.
        out = await svc.list_creatures()
        for info in out:
            assert info.is_running is False


# ── runtime_graph_snapshot ───────────────────────────────────────


class TestRuntimeGraphSnapshot:
    async def test_returns_dict(self):
        svc = await _make_service()
        try:
            snap = await svc.runtime_graph_snapshot()
            # The snapshot describes the one real graph holding alice+bob.
            assert "version" in snap
            assert len(snap["graphs"]) == 1
            members = {c["creature_id"] for c in snap["graphs"][0]["creatures"]}
            assert members == {"alice", "bob"}
        finally:
            await svc.shutdown()


# ── subscribe ────────────────────────────────────────────────────


class TestSubscribe:
    async def test_returns_async_iterator(self):
        import asyncio

        from kohakuterrarium.terrarium.creature.host import Creature

        svc = await _make_service()
        try:
            received = []

            async def consume():
                async for ev in svc.subscribe():
                    received.append(ev)

            task = asyncio.create_task(consume())
            await asyncio.sleep(0)
            # A real engine mutation flows through the service stream.
            agent = _FakeAgent(name="dave")
            await svc.engine.add_creature(
                Creature(creature_id="dave", name="dave", agent=agent)
            )
            await asyncio.sleep(0)
            task.cancel()
            assert any(
                ev.kind == EventKind.CREATURE_STARTED and ev.creature_id == "dave"
                for ev in received
            )
        finally:
            await svc.shutdown()

    async def test_subscribe_with_filter(self):
        import asyncio

        from kohakuterrarium.terrarium.creature.host import Creature

        svc = await _make_service()
        try:
            received = []

            async def consume():
                async for ev in svc.subscribe(
                    EventFilter(kinds={EventKind.CREATURE_STOPPED})
                ):
                    received.append(ev)

            task = asyncio.create_task(consume())
            await asyncio.sleep(0)
            # add_creature emits CREATURE_STARTED — filtered out.
            agent = _FakeAgent(name="erin")
            await svc.engine.add_creature(
                Creature(creature_id="erin", name="erin", agent=agent)
            )
            # remove_creature emits CREATURE_STOPPED — passes the filter.
            await svc.engine.remove_creature("erin")
            await asyncio.sleep(0)
            task.cancel()
            assert [ev.kind for ev in received] == [EventKind.CREATURE_STOPPED]
            assert received[0].creature_id == "erin"
        finally:
            await svc.shutdown()


async def test_chat_event_waits_for_accepted_writes_off_loop(tmp_path):
    config = tmp_path / "config.yaml"
    config.write_text("name: history\ninput: {type: none}\noutput: {type: none}\n")
    async with Terrarium() as engine:
        creature = await engine.add_creature(
            str(config),
            llm=ScriptedLLM(["unused"]),
            session=tmp_path / "history.kohakutr",
            io="headless",
        )
        service = LocalTerrariumService(engine)
        store = creature.agent.session_store
        _, eid = store.append_event(creature.name, "text", {"content": "first"})
        assert (await service.chat_event(creature.creature_id, eid))["event"][
            "content"
        ] == "first"
        release, entered = threading.Event(), threading.Event()

        def blocked():
            entered.set()
            assert release.wait(5)

        store.submit(blocked)
        assert await asyncio.to_thread(entered.wait, 3)
        store.submit(
            store.append_event,
            creature.name,
            "text",
            {"event_id": 900, "content": "accepted"},
        )
        reading = asyncio.create_task(service.chat_event(creature.creature_id, 900))
        try:
            await asyncio.sleep(0)
            assert not reading.done(), "event read overtook an accepted write"
        finally:
            release.set()
            result = await reading
        assert result["event"]["content"] == "accepted"
        assert result["creature_id"] == creature.creature_id
        assert store._affinity_worker_ident != threading.get_ident()
        with pytest.raises(KeyError, match="event 9999 not found"):
            await service.chat_event(creature.creature_id, 9999)
