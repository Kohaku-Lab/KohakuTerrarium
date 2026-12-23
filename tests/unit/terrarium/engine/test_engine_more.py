"""Extra branch coverage for :mod:`kohakuterrarium.terrarium.engine.engine`.

Targets the construction classmethods, the additive ``add_creature``
flags, output-wiring passthroughs, and the defensive arms in
``shutdown`` / ``subscribe`` / ``attach_session`` that the happy-path
suite in ``test_engine.py`` does not reach.
"""

import asyncio
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from kohakuterrarium.core.agent import Agent
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.terrarium.engine import engine as engine_mod
from kohakuterrarium.terrarium.events import EngineEvent, EventKind
from kohakuterrarium.modules.output.router.router import OutputRouter
from kohakuterrarium.testing.llm import ScriptedLLM
from kohakuterrarium.testing.output import OutputRecorder
from kohakuterrarium.testing.terrarium import _FakeAgent, TestTerrariumBuilder
from kohakuterrarium.builtins.inputs.none import NoneInput
from kohakuterrarium.modules.trigger.base import BaseTrigger
from kohakuterrarium.terrarium.creature.host import Creature
from kohakuterrarium.terrarium.engine.engine import Terrarium


def _creature(cid: str, *, privileged: bool = False) -> Creature:
    agent = _FakeAgent(name=cid)
    return Creature(
        creature_id=cid,
        name=cid,
        agent=agent,
        is_privileged=privileged,
    )


@pytest.mark.parametrize("state", ["errored", "running", "stopped", "never_started"])
async def test_removal_stops_live_resources_once_regardless_of_status(tmp_path, state):
    class Input(NoneInput):
        async def get_input(self):
            if state == "errored":
                raise RuntimeError("input failed")
            return await super().get_input()

    class Trigger(BaseTrigger):
        stop_calls = 0

        async def wait_for_trigger(self):
            await asyncio.Event().wait()

        async def _on_stop(self):
            self.stop_calls += 1

    config = tmp_path / "config.yaml"
    config.write_text("name: removal\ninput: {type: none}\noutput: {type: none}\n")
    agent = await Agent.build(
        str(config), llm=ScriptedLLM(["unused"]), io="headless", input_module=Input()
    )
    trigger = Trigger()
    await agent.trigger_manager.add(trigger, trigger_id="probe", autostart=False)
    creature = Creature(creature_id="removal", name="removal", agent=agent)
    engine = Terrarium()
    try:
        await engine.add_creature(creature, start=False, session=False)
        if state != "never_started":
            await engine.start(creature)
        if state == "errored":
            with pytest.raises(RuntimeError, match="input failed"):
                await creature._input_task
            assert creature.status == "error"
            assert not creature.is_running
            assert agent.is_running
            assert trigger.is_running
        elif state == "stopped":
            await creature.stop()
        consumer = getattr(agent, "_consumer_task", None)
        stop_requested = creature.stop_requested
        await engine.remove_creature(creature)
        assert engine.list_creatures() == []
        assert engine.list_graphs() == []
        assert not agent.is_running
        assert consumer is None or consumer.done()
        assert creature._input_task is None
        assert not trigger.is_running
        assert trigger.stop_calls == (0 if state == "never_started" else 1)
        assert creature.stop_requested == stop_requested
    finally:
        await creature.stop(requested=False)
        await engine.shutdown()


# ── construction classmethods ──────────────────────────────────


class TestConstructionClassmethods:
    async def test_from_recipe_delegates(self, monkeypatch):
        captured = {}

        async def fake_apply_recipe(self, recipe, *, pwd=None, **kw):
            captured["recipe"] = recipe
            captured["pwd"] = pwd
            return None

        monkeypatch.setattr(Terrarium, "apply_recipe", fake_apply_recipe)
        t = await Terrarium.from_recipe("/some/recipe.yaml", pwd="/cwd")
        try:
            assert isinstance(t, Terrarium)
            assert captured == {"recipe": "/some/recipe.yaml", "pwd": "/cwd"}
        finally:
            await t.shutdown()

    async def test_resume_preflights_before_constructing_runtime(self, monkeypatch):
        events = []
        monkeypatch.setattr(engine_mod._resume, "resolve_resume_path", Path)

        def fake_prepare(store, **kwargs):
            events.append(("preflight", store, kwargs))
            return object()

        class ProbeTerrarium(Terrarium):
            def __init__(self, **kwargs):
                events.append(("construct", kwargs))
                super().__init__(**kwargs)

        async def fake_resume(engine, store, **kwargs):
            events.append(("adopt", store, kwargs))

        monkeypatch.setattr(
            engine_mod._resume, "prepare_resume_workspace", fake_prepare
        )
        monkeypatch.setattr(engine_mod._resume, "resume_into_engine", fake_resume)
        engine = await ProbeTerrarium.resume(
            "saved", workspace_overrides={"gap": "/new"}
        )
        assert [event[0] for event in events] == ["preflight", "construct", "adopt"]
        assert "prepared_workspace" not in events[-1][2]
        await engine.shutdown()

    async def test_resume_delegates(self, monkeypatch):
        captured = {}
        monkeypatch.setattr(engine_mod._resume, "resolve_resume_path", Path)

        prepared = object()

        def fake_prepare(store, **kwargs):
            assert store == Path("s.kohakutr")
            assert kwargs == {"pwd": "/wd", "workspace_overrides": None}
            return prepared

        async def fake_resume(
            engine,
            store,
            *,
            pwd=None,
            llm=None,
            prepared_workspace=None,
            missing_images="warn",
            image_repair_confirmation=None,
            io="config",
        ):
            captured["store"] = store
            captured["pwd"] = pwd
            captured["llm"] = llm
            captured["io"] = io
            captured["prepared_workspace"] = prepared_workspace
            captured["missing_images"] = missing_images
            captured["image_repair_confirmation"] = image_repair_confirmation
            return "graph-1"

        monkeypatch.setattr(
            engine_mod._resume, "prepare_resume_workspace", fake_prepare
        )
        monkeypatch.setattr(engine_mod._resume, "resume_into_engine", fake_resume)
        t = await Terrarium.resume("s.kohakutr", pwd="/wd", llm="gpt")
        try:
            assert isinstance(t, Terrarium)
            assert t._running is True
            assert captured == {
                "store": Path("s.kohakutr"),
                "pwd": "/wd",
                "llm": "gpt",
                "io": "none",
                "prepared_workspace": None,
                "missing_images": "warn",
                "image_repair_confirmation": None,
            }
        finally:
            await t.shutdown()

    async def test_adopt_session_delegates(self, monkeypatch):
        captured = {}

        async def fake_resume(
            engine,
            store,
            *,
            pwd=None,
            llm=None,
            missing_images="warn",
            image_repair_confirmation=None,
        ):
            captured["store"] = store
            captured["pwd"] = pwd
            captured["llm"] = llm
            captured["missing_images"] = missing_images
            captured["image_repair_confirmation"] = image_repair_confirmation
            return "graph-xyz"

        monkeypatch.setattr(engine_mod._resume, "resume_into_engine", fake_resume)
        t = Terrarium()
        try:
            gid = await t.adopt_session("saved.kohakutr", pwd="/p")
            assert gid == "graph-xyz"
            assert captured == {
                "store": "saved.kohakutr",
                "pwd": "/p",
                "llm": None,
                "missing_images": "warn",
                "image_repair_confirmation": None,
            }
        finally:
            await t.shutdown()

    async def test_with_creature_classmethod(self):
        c = _creature("solo")
        t, creature = await Terrarium.with_creature(c)
        try:
            assert isinstance(t, Terrarium)
            assert creature is c
            assert "solo" in t
        finally:
            await t.shutdown()


# ── add_creature: few prompt builds, nothing left behind ───────


def _solo(folder):
    (folder / "config.yaml").write_text(
        "name: solo\nsystem_prompt: You help.\ntool_format: bracket\n"
        "input: {type: none}\noutput: {type: none}\n",
        encoding="utf-8",
    )
    return str(folder)


@pytest.mark.parametrize("privileged", [False, True])
async def test_adding_a_creature_refreshes_its_prompt_once(
    tmp_path, monkeypatch, privileged
):
    builds = []
    real = Agent._build_aggregated_prompt
    monkeypatch.setattr(
        Agent,
        "_build_aggregated_prompt",
        lambda self: builds.append(self) or real(self),
    )
    announced = []
    real_emit = Terrarium._emit

    def emit(self, event):
        if event.kind is EventKind.CREATURE_ADDED:
            announced.append(
                self.get_creature(event.creature_id).agent.get_system_prompt()
            )
        real_emit(self, event)

    monkeypatch.setattr(Terrarium, "_emit", emit)
    async with Terrarium(pwd=str(tmp_path)) as engine:
        creature = await engine.add_creature(
            _solo(tmp_path),
            llm=ScriptedLLM(["x"]),
            is_privileged=privileged,
            start=False,
        )
        # One for the agent itself, one for all the tools the engine gives it.
        assert builds == [creature.agent] * 2
        prompt = creature.agent.get_system_prompt()
        assert announced == [prompt]
        assert "send_channel" in prompt and "drive_create" in prompt
        assert (creature.agent.registry.get_tool("group_drive") is not None) is (
            privileged
        )
        creature.agent.refresh_system_prompt()
        assert creature.agent.get_system_prompt() == prompt


async def test_a_creature_whose_tools_fail_to_attach_is_removed(tmp_path, monkeypatch):
    async with Terrarium(pwd=str(tmp_path)) as engine:

        def fail(*_args, **_kwargs):
            raise RuntimeError("cannot finish")

        monkeypatch.setattr(engine._drive_runtime, "attach_creature", fail)
        with pytest.raises(RuntimeError, match="cannot finish"):
            await engine.add_creature(_solo(tmp_path), llm=ScriptedLLM(["x"]))
        assert engine.list_creatures() == []
        assert engine.list_graphs() == []


# ── add_creature additive flags + build path ───────────────────


class TestAddCreatureBranches:
    async def test_build_creature_path(self, monkeypatch):
        built = _creature("built")

        def fake_build(
            config,
            *,
            creature_id=None,
            pwd=None,
            llm=None,
            io="config",
            strict=True,
            tools=None,
            plugins=None,
            fallback_llm=None,
        ):
            assert config == "some-config-path"
            return built

        monkeypatch.setattr(engine_mod, "build_creature", fake_build)
        t = Terrarium()
        try:
            out = await t.add_creature("some-config-path")
            assert out is built
            assert "built" in t
        finally:
            await t.shutdown()

    async def test_creature_id_override(self):
        c = _creature("original")
        t = Terrarium()
        try:
            await t.add_creature(c, creature_id="renamed")
            assert c.creature_id == "renamed"
            assert "renamed" in t
            assert "original" not in t
        finally:
            await t.shutdown()

    async def test_duplicate_creature_id_raises(self):
        # creature_id is the dict key the engine indexes every creature
        # by; a silent overwrite would orphan the first (running) agent.
        # So a duplicate id MUST raise, and the original must survive
        # untouched.
        t = Terrarium()
        try:
            first = await t.add_creature(_creature("dup"))
            with pytest.raises(ValueError, match="already exists"):
                await t.add_creature(_creature("dup"))
            # The original creature is still the one the engine holds.
            assert t.get_creature("dup") is first
            assert len(t) == 1
        finally:
            await t.shutdown()

    async def test_a_creature_is_privileged_unless_another_one_spawns_it(self):
        async with Terrarium() as t:
            mine = await t.add_creature(_creature("mine"))
            graph = mine.graph_id
            spawned = await t.add_creature(
                _creature("spawned"), graph=graph, parent_creature_id="mine"
            )
            member = await t.add_creature(
                _creature("member"), graph=graph, is_privileged=False
            )
            assert [c.is_privileged for c in (mine, spawned, member)] == [
                True,
                False,
                False,
            ]
            assert [c.generation for c in (spawned, member)] == [1, 1]

    async def test_joining_a_watched_graph_makes_a_creature_watched(self):
        """A worker added while its team's page is closed still has somebody to ask."""

        def routed(cid: str) -> Creature:
            creature = _creature(cid)
            creature.agent.output_router = OutputRouter(OutputRecorder())
            return creature

        lead, worker, stranger = routed("lead"), routed("worker"), routed("stranger")
        async with Terrarium() as engine:
            await engine.add_creature(lead)
            lead.agent.output_router.note_answer()
            await engine.add_creature(worker, graph=lead.graph_id)
            await engine.add_creature(stranger)
            assert worker.agent.output_router.attended is True
            assert stranger.agent.output_router.attended is False

            # Somebody opens the stranger's page after its worker has joined.
            late = routed("late")
            await engine.add_creature(late, graph=stranger.graph_id)
            assert late.agent.output_router.attended is False
            stranger.agent.output_router.note_answer()
            assert late.agent.output_router.attended is True

    async def test_parent_creature_id_assigned(self):
        c = _creature("child")
        t = Terrarium()
        try:
            await t.add_creature(c, parent_creature_id="parent-1")
            assert c.parent_creature_id == "parent-1"
        finally:
            await t.shutdown()

    async def test_a_prebuilt_privileged_creature_is_not_demoted(self):
        async with Terrarium() as t:
            c = await t.add_creature(
                _creature("born-priv", privileged=True), is_privileged=False
            )
            assert c.is_privileged is True

    async def test_a_refused_admission_leaves_no_trace(self):
        def refuse():
            raise ValueError("no room")

        async with Terrarium() as t:
            first = await t.add_creature(_creature("a"))
            with pytest.raises(ValueError, match="no room"):
                await t.add_creature(
                    _creature("b"), graph=first.graph_id, _admit=refuse
                )
            assert t.get_graph(first.graph_id).creature_ids == {"a"}
            # The id is free again.
            await t.add_creature(_creature("b"), graph=first.graph_id)

    async def test_removal_hands_children_and_channels_over(self):
        async with Terrarium() as t:
            top = await t.add_creature(_creature("top"))
            graph = top.graph_id
            for name, parent in (("mid", "top"), ("low", "mid"), ("low2", "mid")):
                await t.add_creature(
                    _creature(name), graph=graph, parent_creature_id=parent
                )
            await t.add_channel(graph, "work", creator="mid")
            events = t.subscribe()
            await t.remove_creature("mid")
            seen = []
            while len(seen) < 2:
                event = await asyncio.wait_for(anext(events), 2)
                if event.kind == EventKind.PARENT_LINK_CHANGED:
                    seen.append((event.creature_id, event.payload))
            assert seen == [
                (name, {"parent": "top", "change": "handed_over"})
                for name in ("low", "low2")
            ]
            assert t.get_graph(graph).channels["work"].creator == "top"
            assert t.get_creature("low").parent_creature_id == "top"

            await t.remove_creature("top", subtree=True)
            assert t.list_creatures() == [] and t.list_graphs() == []

    async def test_channel_update_reaches_the_live_channel(self):
        async with Terrarium() as t:
            c = await t.add_creature(_creature("a"))
            await t.add_channel(c.graph_id, "work", "old", creator="a")
            info = await t.update_channel(
                c.graph_id, "work", description="new", closed=True
            )
            assert (info.description, info.closed, info.creator) == ("new", True, "a")
            live = t.environment(c.graph_id).shared_channels.get("work")
            assert live.description == "new"
            info = await t.update_channel(c.graph_id, "work", closed=False)
            assert (info.description, info.closed) == ("new", False)
            with pytest.raises(KeyError):
                await t.update_channel(c.graph_id, "none", closed=True)

    async def test_channel_of_an_unknown_creature_is_refused(self):
        async with Terrarium() as t:
            c = await t.add_creature(_creature("a"))
            with pytest.raises(KeyError, match="nobody"):
                await t.add_channel(c.graph_id, "work", creator="nobody")
            assert t.get_graph(c.graph_id).channels == {}


# ── output wiring passthroughs ─────────────────────────────────


class TestOutputWiring:
    async def test_wire_and_unwire_output_edge(self):
        t = await TestTerrariumBuilder().with_creature("alice").build()
        try:
            events = []

            async def consume():
                async for ev in t.subscribe():
                    events.append(ev)

            task = asyncio.create_task(consume())
            await asyncio.sleep(0)

            edge_id = await t.wire_output("alice", "bob")
            # The new edge is actually present in the listing and points
            # at the requested target.
            edges = t.list_output_wiring("alice")
            match = [e for e in edges if e["id"] == edge_id]
            assert len(match) == 1
            assert match[0]["to"] == "bob"

            removed = await t.unwire_output("alice", edge_id)
            assert removed is True
            # The edge is gone after removal.
            assert t.list_output_wiring("alice") == []
            # Removing a non-existent edge returns False, no event.
            assert await t.unwire_output("alice", "wire_missing") is False

            await asyncio.sleep(0)
            task.cancel()
            # Exactly one add + one remove event, each carrying the edge id;
            # the failed removal emitted nothing.
            wire_events = [
                e
                for e in events
                if e.kind
                in (EventKind.OUTPUT_WIRE_ADDED, EventKind.OUTPUT_WIRE_REMOVED)
            ]
            assert [e.kind for e in wire_events] == [
                EventKind.OUTPUT_WIRE_ADDED,
                EventKind.OUTPUT_WIRE_REMOVED,
            ]
            for e in wire_events:
                assert e.creature_id == "alice"
                assert e.payload["edge_id"] == edge_id
        finally:
            await t.shutdown()

    async def test_wire_and_unwire_output_sink(self):
        t = await TestTerrariumBuilder().with_creature("alice").build()
        try:
            sink = MagicMock()
            router = t.get_creature("alice").agent.output_router
            sink_id = await t.wire_output_sink("alice", sink)
            # The sink is actually attached to the creature's router.
            assert sink in router._secondary_outputs
            assert await t.unwire_output_sink("alice", sink_id) is True
            # Removal detaches it from the router.
            assert sink not in router._secondary_outputs
            # Second removal: already gone.
            assert await t.unwire_output_sink("alice", sink_id) is False
        finally:
            await t.shutdown()


# ── apply_recipe llm passthrough ──────────────────────


class TestApplyRecipeOverride:
    async def test_llm_forwarded(self, monkeypatch):
        captured = {}

        async def fake_apply(engine, recipe, **kwargs):
            captured.update(kwargs)
            return None

        monkeypatch.setattr(engine_mod._recipe, "apply_recipe", fake_apply)
        t = Terrarium()
        try:
            await t.apply_recipe("r.yaml", llm="claude")
            assert captured["llm"] == "claude"
        finally:
            await t.shutdown()


# ── lifecycle defensive arms ───────────────────────────────────


class TestLifecycleDefensive:
    async def test_stop_graph_unknown_is_noop(self):
        t = Terrarium()
        try:
            # Unknown graph id → silent return, nothing raised.
            await t.stop_graph("ghost-graph")
        finally:
            await t.shutdown()

    async def test_shutdown_early_return_when_idle(self):
        t = Terrarium()
        t._running = False
        # No creatures + not running → the early-return arm.
        await t.shutdown()
        assert t._running is False

    async def test_shutdown_swallows_creature_stop_error(self):
        t = await TestTerrariumBuilder().with_creature("alice").build()
        c = t.get_creature("alice")

        async def boom():
            raise RuntimeError("stop blew up")

        c.stop = boom
        # Must not propagate — _shutdown_log_warning logs and moves on.
        await t.shutdown()
        assert t._running is False


# ── subscribe defensive arms ───────────────────────────────────


class TestSubscribeDefensive:
    async def test_none_sentinel_ends_iteration(self):
        t = Terrarium()
        try:
            received = []

            async def consume():
                async for ev in t.subscribe():
                    received.append(ev)

            task = asyncio.create_task(consume())
            await asyncio.sleep(0)
            # Push a real event, then the None sentinel to end the loop.
            sub = t._subscribers[0]
            sub.queue.put_nowait(
                EngineEvent(kind=EventKind.CREATURE_STARTED, creature_id="x")
            )
            sub.queue.put_nowait(None)
            await asyncio.wait_for(task, timeout=1.0)
            assert len(received) == 1
        finally:
            await t.shutdown()

    async def test_finally_handles_already_removed_subscriber(self):
        t = Terrarium()
        try:

            async def consume():
                async for _ in t.subscribe():
                    pass

            task = asyncio.create_task(consume())
            await asyncio.sleep(0)
            # Simulate the subscriber being dropped elsewhere — the
            # finally block's remove() must swallow the ValueError.
            t._subscribers.clear()
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task
        finally:
            await t.shutdown()


# ── attach_session branches ────────────────────────────────────


class TestAttachSessionBranches:
    async def test_retro_wires_channel_persistence(self, tmp_path):

        t = (
            await TestTerrariumBuilder()
            .with_creature("alice")
            .with_channel("chat")
            .build()
        )
        store = SessionStore(str(tmp_path / "s.kohakutr"))
        try:
            gid = t.list_graphs()[0].graph_id
            # Channel registered before attach → the retro-wire loop runs.
            await t.attach_session(gid, store)
            assert t._session_stores[gid] is store
            # The pre-existing "chat" channel got persistence wired
            # retroactively — without this, sends before attach vanish.
            env = t._environments[gid]
            chat = env.shared_channels._channels["chat"]
            assert chat._terrarium_graph_id == gid
        finally:
            await t.shutdown()
            store.close()

    async def test_skips_missing_creature_in_topology(self, tmp_path):

        t = await TestTerrariumBuilder().with_creature("alice").build()
        store = SessionStore(str(tmp_path / "s.kohakutr"))
        try:
            gid = t.list_graphs()[0].graph_id
            # Drop the creature handle but leave it in the topology so
            # the attach loop hits the ``c is None: continue`` arm.
            t._creatures.pop("alice")
            await t.attach_session(gid, store)
            assert t._session_stores[gid] is store
        finally:
            await t.shutdown()
            store.close()

    async def test_uses_attach_session_store_when_available(self, tmp_path):

        t = await TestTerrariumBuilder().with_creature("alice").build()
        store = SessionStore(str(tmp_path / "s.kohakutr"))
        try:
            c = t.get_creature("alice")
            attached = []
            c.agent.attach_session_store = attached.append
            gid = t.list_graphs()[0].graph_id
            await t.attach_session(gid, store)
            assert attached == [store]
        finally:
            await t.shutdown()
            store.close()
