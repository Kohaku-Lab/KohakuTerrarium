"""Mock-based unit tests for the per-creature delegate methods on
:class:`LocalTerrariumService`.

The existing ``test_service.py`` uses a real engine with a fake agent;
that fake doesn't implement the agent-level surfaces (scratchpad,
regenerate, edit_and_rerun, executor.get_running_jobs, etc.) that
service delegates exercise.  This file targets those delegates with a
mock-style agent so each branch flips.
"""

from contextlib import asynccontextmanager
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from kohakuterrarium.core.config.types import AgentConfig, InputConfig, OutputConfig
from kohakuterrarium.core.conversation.continuation import load_persisted_branch_view
from kohakuterrarium.errors import ConflictError
from kohakuterrarium.modules.plugin.base import BasePlugin
from kohakuterrarium.modules.plugin.manager.manager import PluginManager
from kohakuterrarium.session.history.branch_paths import InvalidBranchViewError
from kohakuterrarium.session.history.raw import (
    TargetUserMessageNotFoundError,
    UserMessageSelector,
)
from kohakuterrarium.terrarium.engine.engine import Terrarium
from kohakuterrarium.terrarium.service import service as svc_mod
from kohakuterrarium.terrarium.service.service import LocalTerrariumService
from kohakuterrarium.testing.llm import ScriptEntry, ScriptedLLM
from kohakuterrarium.testing.terrarium import TestTerrariumBuilder


class _NamedPlugin(BasePlugin):
    """Minimal real ``BasePlugin`` — just a name — for registering into
    a real ``PluginManager`` so toggle delegates hit the genuine
    enable/disable surface instead of an invented ``set_plugin_enabled``.
    """

    def __init__(self, name: str) -> None:
        super().__init__()
        self.name = name


# ── helpers ───────────────────────────────────────────────────


class _MockAgent:
    def __init__(self):
        self.scratchpad = SimpleNamespace(to_dict=lambda: {"k": "v"})
        self.config = SimpleNamespace(model="m", name="c")
        self.trigger_manager = SimpleNamespace(list=lambda: [])
        self.registry = SimpleNamespace(list_tools=lambda: [], get_tool=lambda n: None)
        self.native_tool_options = SimpleNamespace(
            get=lambda n: {},
            list=lambda: {},
            set=lambda n, v: v,
        )
        self.plugins = None
        self.plugin_manager = None
        self.workspace = SimpleNamespace(get=lambda: "/wd", set=lambda p: p)
        self.executor = SimpleNamespace(
            get_running_jobs=lambda: [SimpleNamespace(to_dict=lambda: {"id": "j1"})],
            cancel=AsyncMock(return_value=True),
            _working_dir="/wd",
        )
        self.subagent_manager = SimpleNamespace(
            get_running_jobs=lambda: [],
            cancel=AsyncMock(return_value=False),
        )
        self.regenerate_last_response = AsyncMock()
        self.edit_and_rerun = AsyncMock(return_value=True)
        self.rewound: list[int] = []
        self.interrupt = MagicMock()
        self.interrupt_and_wait = AsyncMock(side_effect=self.interrupt)
        self.is_processing = False
        self._interrupt_direct_job = MagicMock(return_value=False)
        self._promote_handle = MagicMock(return_value=True)
        self.session = None
        self.session_store = None
        self.conversation_history = []
        self._processing_task = None
        self._direct_job_meta = {}
        self.input_module = None

    async def rewind_to(self, index):
        self.rewound.append(index)

    def get_system_prompt(self):
        return "you are X"

    def switch_model(self, model):
        self.config.model = model


class _MockCreature:
    def __init__(self):
        self.creature_id = "cid"
        self.name = "alice"
        self.graph_id = "g1"
        self.agent = _MockAgent()
        self.is_running = True
        self.is_privileged = False
        self.parent_creature_id = None
        self.listen_channels = []
        self.send_channels = []


def _build_service():
    engine = MagicMock()
    engine.list_output_wiring = MagicMock(return_value=[])
    engine.wire_output = AsyncMock(return_value="edge-1")
    engine.unwire_output = AsyncMock(return_value=True)
    engine.unwire_output_sink = AsyncMock(return_value=True)
    engine.add_creature = AsyncMock()
    engine.remove_creature = AsyncMock()
    engine.start = AsyncMock()
    engine.stop = AsyncMock()
    engine.wake = AsyncMock(return_value=False)
    engine.shutdown = AsyncMock()
    engine.checkpoint_graph = AsyncMock(return_value=True)
    engine.add_channel = AsyncMock()
    engine.remove_channel = AsyncMock()
    engine.connect = AsyncMock()
    engine.disconnect = AsyncMock()
    engine.status = MagicMock(return_value={})
    engine.list_creatures = MagicMock(return_value=[])
    engine.list_graphs = MagicMock(return_value=[])
    engine._environments = {}
    engine._creatures = {}
    engine._session_stores = {}
    creature = _MockCreature()
    creature.inject_input = AsyncMock()

    def _chat_iter():
        async def gen():
            yield "x"

        return gen()

    creature.chat = MagicMock(return_value=_chat_iter())
    engine.get_creature = MagicMock(return_value=creature)
    return LocalTerrariumService(engine), creature


async def _real_service(*names, separate_graphs=False):
    """A service over a real engine hosting fake agents named ``names``."""
    builder = TestTerrariumBuilder()
    for name in names:
        builder = builder.with_creature(name)
    if separate_graphs:
        builder = builder.with_separate_graphs()
    engine = await builder.build()
    return LocalTerrariumService(engine), engine


def _real_agent_config(name, tmp_path, *, startup_trigger=None):
    config = AgentConfig(
        name=name,
        llm_profile="test/scripted",
        model="scripted-model",
        provider="test",
        api_key_env="",
        system_prompt=f"You are {name}.",
        include_tools_in_prompt=True,
        include_hints_in_prompt=False,
        tool_format="bracket",
        agent_path=tmp_path,
        input=InputConfig(type="none"),
        output=OutputConfig(type="none"),
        tools=[],
    )
    if startup_trigger is not None:
        config.startup_trigger = startup_trigger
    return config


@asynccontextmanager
async def _stopped_real_service(
    tmp_path,
    script,
    *,
    prompts=(),
    startup_trigger=None,
    session=None,
):
    sessions = tmp_path / "sessions"
    sessions.mkdir(exist_ok=True)
    async with Terrarium(pwd=str(tmp_path), session_dir=str(sessions)) as engine:
        llm = ScriptedLLM(script)
        creature = await engine.add_creature(
            _real_agent_config("alice", tmp_path, startup_trigger=startup_trigger),
            llm=llm,
            io="headless",
            session=session,
        )
        if startup_trigger:
            await creature.wait_restoration_ready()
        for prompt in prompts:
            result = await creature.run(prompt, timeout=5)
            assert result.ok, result.error
        if creature.is_running:
            await engine.stop(creature)
        yield LocalTerrariumService(engine), creature, llm


def _assert_rerun(creature, llm, turn, prompt, reply):
    assert llm.call_count == 3
    assert llm.last_user_message == prompt
    store = creature.agent.session_store
    name = creature.agent.config.name
    view = load_persisted_branch_view(store, name)
    assert view[turn] == 2
    events = [
        e
        for e in store.get_events(name)
        if e.get("turn_index") == turn
        and e.get("branch_id") == 2
        and e["type"] in ("user_message", "text_chunk")
    ]
    assert [(e["type"], e["content"]) for e in events] == [
        ("user_message", prompt),
        ("text_chunk", reply),
    ]
    assert events[0]["parent_branch_path"] == ([[1, 1]] if turn == 2 else [])


def _dialogue(creature):
    return [
        (message["role"], message["content"])
        for message in creature.agent.controller.conversation.to_messages()
        if message["role"] != "system"
    ]


def _event_log(creature):
    store = creature.agent.session_store
    if store is None:
        return None
    return [
        (
            event.get("event_id"),
            event.get("type"),
            event.get("turn_index"),
            event.get("branch_id"),
            event.get("content"),
        )
        for event in store.get_events(creature.agent.config.name)
    ]


# ── lifecycle (lines 555-565, 567-577) ────────────────────────


class TestLifecycle:
    async def test_add_creature_local_path(self):
        svc, c = _build_service()
        svc._engine.add_creature.return_value = c
        out = await svc.add_creature("/some/config")
        assert out.creature_id == "cid"

    async def test_add_creature_with_kwargs(self):
        svc, c = _build_service()
        svc._engine.add_creature.return_value = c
        out = await svc.add_creature(
            "/some/config",
            graph_id="g1",
            creature_id="cid-x",
            is_privileged=True,
            parent_creature_id="p",
            start=False,
            pwd="/wd",
            llm="m",
        )
        assert out.creature_id == "cid"

    async def test_remove_creature(self):
        svc, engine = await _real_service("alice", "bob")
        try:
            await svc.remove_creature("alice")
            assert "alice" not in engine
            assert "bob" in engine
        finally:
            await engine.shutdown()

    async def test_start_stop_creature(self):
        svc, engine = await _real_service("alice")
        try:
            creature = engine.get_creature("alice")
            await svc.stop_creature("alice")
            assert creature.is_running is False
            assert creature.agent.stop_calls == 1
            await svc.start_creature("alice")
            assert creature.is_running is True
            assert creature.agent.start_calls == 2
        finally:
            await engine.shutdown()

    async def test_shutdown(self):
        svc, engine = await _real_service("alice", "bob")
        await svc.shutdown()
        assert not any(c.is_running for c in engine.list_creatures())


# ── channel ops ──────────────────────────────────────────────


class TestChannels:
    async def test_add_and_remove_channel(self):
        svc, engine = await _real_service("alice")
        try:
            graph_id = engine.get_creature("alice").graph_id
            await svc.add_channel(graph_id, "chat", "desc")
            assert engine.get_graph(graph_id).channels["chat"].description == "desc"
            await svc.remove_channel(graph_id, "chat")
            assert "chat" not in engine.get_graph(graph_id).channels
        finally:
            await engine.shutdown()

    async def test_connect_merges_graphs_and_disconnect_splits_them(self):
        svc, engine = await _real_service("alice", "bob", separate_graphs=True)
        try:
            alice, bob = engine.get_creature("alice"), engine.get_creature("bob")
            assert alice.graph_id != bob.graph_id
            await svc.connect("alice", "bob", channel="x")
            assert alice.graph_id == bob.graph_id
            assert "x" in engine.get_graph(alice.graph_id).channels
            await svc.disconnect("alice", "bob", channel="x")
            assert alice.graph_id != bob.graph_id
        finally:
            await engine.shutdown()


# ── interaction ───────────────────────────────────────────────


class TestInteraction:
    async def test_inject_input(self):
        svc, engine = await _real_service("alice")
        try:
            await svc.inject_input("alice", "hello", source="api")
            assert engine.get_creature("alice").agent.injected == [("hello", "api")]
        finally:
            await engine.shutdown()

    async def test_chat_delegates(self):
        svc, c = _build_service()
        stream = svc.chat("cid", "hi")
        svc._engine.wake.assert_not_awaited()
        chunks = [chunk async for chunk in stream]
        svc._engine.wake.assert_awaited_once_with(c)
        c.chat.assert_called_once_with("hi")
        assert chunks == ["x"]


# ── per-creature control (jobs / interrupt) ───────────────────


class TestJobs:
    async def test_interrupt(self):
        svc, engine = await _real_service("alice")
        try:
            agent = engine.get_creature("alice").agent
            agent.is_processing = True
            await svc.interrupt("alice")
            assert agent.is_processing is False
        finally:
            await engine.shutdown()

    async def test_list_jobs(self):
        svc, _ = _build_service()
        out = await svc.list_jobs("cid")
        assert out == [{"id": "j1"}]

    async def test_stop_job_via_direct(self):
        svc, c = _build_service()
        c.agent._interrupt_direct_job.return_value = True
        out = await svc.stop_job("cid", "j1")
        assert out is True

    async def test_stop_job_via_executor(self):
        svc, c = _build_service()
        c.agent._interrupt_direct_job.return_value = False
        c.agent.executor.cancel = AsyncMock(return_value=True)
        out = await svc.stop_job("cid", "j1")
        assert out is True

    async def test_stop_job_via_subagent(self):
        svc, c = _build_service()
        c.agent._interrupt_direct_job.return_value = False
        c.agent.executor.cancel = AsyncMock(return_value=False)
        c.agent.subagent_manager.cancel = AsyncMock(return_value=True)
        out = await svc.stop_job("cid", "j1")
        assert out is True

    async def test_promote_job(self):
        svc, c = _build_service()
        out = await svc.promote_job("cid", "j1")
        assert out is True


# ── per-creature reads/writes via creature_ops ────────────────


class TestPerCreatureOps:
    async def test_chat_history(self):
        svc, _ = _build_service()
        out = await svc.chat_history("cid")
        assert out["creature_id"] == "cid"

    async def test_chat_branches(self):
        svc, _ = _build_service()
        out = await svc.chat_branches("cid")
        assert isinstance(out, list)

    async def test_regenerate(self):
        svc, c = _build_service()
        out = await svc.regenerate("cid", turn_index=1)
        assert out["status"] == "completed"
        assert out["request_id"]
        c.agent.regenerate_last_response.assert_awaited()

    async def test_edit_message(self):
        # Successful edits return a dict carrying the freshly-opened
        # branch — the frontend reads ``branch_id`` to promote its
        # <N/M> navigator without waiting for the post-turn resync.
        svc, c = _build_service()
        out = await svc.edit_message("cid", 2, "new content")
        assert isinstance(out, dict)
        assert out["status"] == "completed"
        assert out["request_id"]
        c.agent.edit_and_rerun.assert_awaited()

    async def test_stopped_tail_regenerate_wakes_and_reruns_tail(self, tmp_path):
        async with _stopped_real_service(
            tmp_path,
            ["first reply", "second reply", "tail reply"],
            prompts=("first prompt", "second prompt"),
        ) as (svc, creature, llm):
            assert creature.is_running is False
            out = await svc.regenerate(creature.creature_id)
            assert out["status"] == "completed"
            assert (out["turn_index"], out["branch_id"]) == (2, 2)
            _assert_rerun(creature, llm, 2, "second prompt", "tail reply")
            assert creature.is_running is True
            assert creature.status == "idle"
            assert _dialogue(creature) == [
                ("user", "first prompt"),
                ("assistant", "first reply"),
                ("user", "second prompt"),
                ("assistant", "tail reply"),
            ]

    async def test_stopped_explicit_regenerate_wakes_and_targets_turn(self, tmp_path):
        async with _stopped_real_service(
            tmp_path,
            ["first reply", "second reply", "turn one reply"],
            prompts=("first prompt", "second prompt"),
        ) as (svc, creature, llm):
            out = await svc.regenerate(creature.creature_id, turn_index=1)
            _assert_rerun(creature, llm, 1, "first prompt", "turn one reply")
            assert out["status"] == "completed"
            assert (out["turn_index"], out["branch_id"]) == (1, 2)
            assert creature.is_running is True
            assert creature.status == "idle"
            assert _dialogue(creature) == [
                ("user", "first prompt"),
                ("assistant", "turn one reply"),
            ]

    async def test_stopped_edit_wakes_and_replaces_target(self, tmp_path):
        async with _stopped_real_service(
            tmp_path,
            ["first reply", "second reply", "edited reply"],
            prompts=("first prompt", "second prompt"),
        ) as (svc, creature, llm):
            msg_idx = next(
                i
                for i, message in enumerate(
                    creature.agent.controller.conversation.get_messages()
                )
                if message.role == "user"
            )
            out = await svc.edit_message(creature.creature_id, msg_idx, "edited prompt")
            _assert_rerun(creature, llm, 1, "edited prompt", "edited reply")
            assert out["status"] == "completed"
            assert (out["turn_index"], out["branch_id"]) == (1, 2)
            assert creature.is_running is True
            assert creature.status == "idle"
            assert _dialogue(creature) == [
                ("user", "edited prompt"),
                ("assistant", "edited reply"),
            ]

    async def test_invalid_and_stale_targets_stay_stopped_without_writes(
        self, tmp_path
    ):
        async with _stopped_real_service(
            tmp_path,
            ["first reply", "second reply"],
            prompts=("first prompt", "second prompt"),
        ) as (svc, creature, llm):
            cid = creature.creature_id
            events_before = _event_log(creature)
            dialogue_before = _dialogue(creature)
            calls_before = llm.call_count
            with pytest.raises(ValueError, match="cannot be edited"):
                await svc.edit_message(cid, 0, "bad edit")
            with pytest.raises(ValueError, match="cannot be edited"):
                await svc.edit_message(cid, 99, "bad edit", branch_view={})
            with pytest.raises(InvalidBranchViewError):
                await svc.edit_message(cid, 0, "bad edit", branch_view={1: 99})
            target = UserMessageSelector(event_id=999_999, turn_index=1, branch_id=1)
            with pytest.raises(TargetUserMessageNotFoundError):
                await svc.edit_message(cid, 0, "bad edit", target=target)
            with pytest.raises(TargetUserMessageNotFoundError):
                await svc.regenerate(cid, target=target)
            out = await svc.regenerate(cid, turn_index=99)
            assert out["status"] == "completed"
            assert creature.is_running is False
            assert creature.status == "stopped"
            assert _event_log(creature) == events_before
            assert _dialogue(creature) == dialogue_before
            assert llm.call_count == calls_before

    async def test_empty_history_regenerate_stays_stopped_without_writes(
        self, tmp_path
    ):
        async with _stopped_real_service(tmp_path, ["unused"]) as (svc, creature, llm):
            events_before = _event_log(creature)
            dialogue_before = _dialogue(creature)
            calls_before = llm.call_count
            out = await svc.regenerate(creature.creature_id)
            assert out["status"] == "completed"
            assert creature.is_running is False
            assert creature.status == "stopped"
            assert _event_log(creature) == events_before
            assert _dialogue(creature) == dialogue_before
            assert llm.call_count == calls_before

    async def test_no_session_invalid_turn_stays_stopped(self, tmp_path):
        async with _stopped_real_service(
            tmp_path,
            ["seed reply"],
            prompts=("seed prompt",),
            session=False,
        ) as (svc, creature, llm):
            assert creature.agent.session_store is None
            dialogue_before = _dialogue(creature)
            calls_before = llm.call_count
            out = await svc.regenerate(creature.creature_id, turn_index=99)
            assert out["status"] == "completed"
            assert creature.is_running is False
            assert creature.status == "stopped"
            assert _dialogue(creature) == dialogue_before
            assert llm.call_count == calls_before

    @pytest.mark.parametrize("action", ["regenerate", "edit"])
    async def test_stopped_startup_trigger_rerun_conflicts_before_wake(
        self, tmp_path, action
    ):
        script = [
            ScriptEntry("boot first", match="startup prompt"),
            ScriptEntry("seed reply", match="seed prompt"),
            ScriptEntry("boot second", match="startup prompt"),
        ]
        async with _stopped_real_service(
            tmp_path,
            script,
            prompts=("seed prompt",),
            startup_trigger={"prompt": "startup prompt"},
        ) as (svc, creature, llm):
            cid = creature.creature_id
            events_before = _event_log(creature)
            dialogue_before = _dialogue(creature)
            calls_before = llm.call_count

            async def rerun():
                if action == "regenerate":
                    return await svc.regenerate(cid)
                messages = creature.agent.controller.conversation.get_messages()
                idx = next(
                    i for i, m in enumerate(messages) if m.content == "seed prompt"
                )
                return await svc.edit_message(cid, idx, "edited")

            with pytest.raises(ConflictError, match="startup_trigger"):
                await rerun()
            assert creature.is_running is False
            assert creature.status == "stopped"
            assert _event_log(creature) == events_before
            assert _dialogue(creature) == dialogue_before
            assert llm.call_count == calls_before
            await svc.engine.start(creature)
            with pytest.raises(ConflictError, match="startup_trigger"):
                await rerun()
            await creature.wait_restoration_ready()
            assert creature.is_running is True
            assert llm.call_count == calls_before + 1
            assert _dialogue(creature)[-2:] == [
                ("user", "startup prompt"),
                ("assistant", "boot second"),
            ]

    async def test_edit_message_rejected_target_returns_false(self):
        # Edits that name a non-user message must surface as a plain
        # ``False`` so the route hands the client a 400. Returning the
        # dict shape here would mask the failure.
        svc, c = _build_service()
        c.agent.edit_and_rerun.return_value = False
        with pytest.raises(ValueError, match="cannot be edited"):
            await svc.edit_message("cid", 2, "new content")

    async def test_rewind(self):
        svc, c = _build_service()
        await svc.rewind("cid", 3)
        assert c.agent.rewound == [3]

    async def test_get_scratchpad(self):
        svc, _ = _build_service()
        out = await svc.get_scratchpad("cid")
        assert out == {"k": "v"}

    async def test_patch_scratchpad(self):
        svc, c = _build_service()
        data = {}

        def setter(k, v):
            data[k] = v

        c.agent.scratchpad = SimpleNamespace(
            to_dict=lambda: dict(data),
            set=setter,
            delete=lambda k: data.pop(k, None),
        )
        out = await svc.patch_scratchpad("cid", {"k": "v"})
        assert out == {"k": "v"}

    async def test_list_triggers(self):
        svc, _ = _build_service()
        out = await svc.list_triggers("cid")
        assert out == []

    async def test_get_env(self):
        svc, _ = _build_service()
        out = await svc.get_env("cid")
        assert "pwd" in out

    async def test_get_system_prompt(self):
        svc, _ = _build_service()
        out = await svc.get_system_prompt("cid")
        assert out["text"] == "you are X"

    async def test_get_set_working_dir(self):
        svc, c = _build_service()
        out = await svc.get_working_dir("cid")
        assert out == "/wd"
        out2 = await svc.set_working_dir("cid", "/new")
        assert out2 == "/new"
        # The new directory is what a restart rebuilds the creature in.
        assert c.build_pwd == "/new"
        svc._engine.checkpoint_graph.assert_awaited_once_with("g1")

    async def test_native_tool_inventory(self):
        svc, _ = _build_service()
        out = await svc.native_tool_inventory("cid")
        assert out == []

    async def test_get_set_native_tool_options(self):
        svc, _ = _build_service()
        out = await svc.get_native_tool_options("cid")
        assert out == {}
        out2 = await svc.set_native_tool_options("cid", "tool", {"k": "v"})
        assert out2 == {"k": "v"}

    async def test_switch_model_via_helper(self):
        svc, c = _build_service()
        out = await svc.switch_model("cid", "new-model")
        assert out == "new-model"
        assert c.agent.config.model == "new-model"

    async def test_switch_model_fallback(self):
        svc, c = _build_service()
        # Strip the helper class-method by replacing the agent with one
        # that lacks switch_model, so the hasattr branch flips.
        new_agent = SimpleNamespace(config=SimpleNamespace(model="m"))
        c.agent = new_agent
        out = await svc.switch_model("cid", "fallback-model")
        assert out == "fallback-model"
        assert new_agent.config.model == "fallback-model"

    async def test_list_plugins_empty(self):
        svc, _ = _build_service()
        out = await svc.list_plugins("cid")
        assert out == []

    async def test_toggle_plugin_no_plugin_manager_raises(self):
        """Regression guard for B-e2e-2: a creature with no plugin
        manager must raise — NOT fabricate a ``{"enabled": True}``
        success. The old delegate reached for a non-existent
        ``agent.set_plugin_enabled`` and returned the requested state
        unconditionally, so this case silently 'succeeded'."""
        svc, _ = _build_service()  # _MockAgent.plugins is None
        with pytest.raises(ValueError):
            await svc.toggle_plugin("cid", "p1", True)

    async def test_toggle_plugin_disables_a_real_plugin(self):
        """Regression guard for B-e2e-2: toggling ``enabled=False``
        actually disables the plugin on the creature's real
        ``PluginManager`` — observable via ``is_enabled``."""
        svc, c = _build_service()
        pm = PluginManager()
        pm.register(_NamedPlugin("p1"))
        c.agent.plugins = pm
        out = await svc.toggle_plugin("cid", "p1", False)
        assert out == {"plugin": "p1", "enabled": False}
        assert pm.is_enabled("p1") is False
        # And re-enabling flips it back on the same real manager.
        out = await svc.toggle_plugin("cid", "p1", True)
        assert out["enabled"] is True
        assert pm.is_enabled("p1") is True

    async def test_toggle_plugin_unknown_raises(self):
        """Regression guard for B-e2e-2: toggling a plugin name the
        creature doesn't have raises ``KeyError`` — never a fabricated
        success that the HTTP/lab surface would 200."""
        svc, c = _build_service()
        pm = PluginManager()
        pm.register(_NamedPlugin("p1"))
        c.agent.plugins = pm
        with pytest.raises(KeyError):
            await svc.toggle_plugin("cid", "ghost", True)


# ── modules / command exec ────────────────────────────────────


class TestModulesAndCommands:
    async def test_list_modules(self):
        svc, _ = _build_service()
        out = await svc.list_modules("cid")
        assert isinstance(out, list)

    async def test_get_module_options_unknown_type(self):
        svc, _ = _build_service()
        with pytest.raises(ValueError):
            await svc.get_module_options("cid", "bad", "x")

    async def test_set_module_options_unknown_type(self):
        svc, _ = _build_service()
        with pytest.raises(ValueError):
            await svc.set_module_options("cid", "bad", "x", {})

    async def test_toggle_module_unknown_type(self):
        svc, _ = _build_service()
        with pytest.raises(ValueError):
            await svc.toggle_module("cid", "bad", "x")

    async def test_execute_command_unknown(self):
        svc, _ = _build_service()
        with pytest.raises(ValueError):
            await svc.execute_command("cid", "no-such")


# ── wiring + output edges ─────────────────────────────────────


class TestWiring:
    async def test_list_output_wiring(self):
        svc, _ = _build_service()
        out = await svc.list_output_wiring("cid")
        assert out == []

    async def test_list_output_wiring_swallows_exception(self):
        svc, _ = _build_service()
        svc._engine.list_output_wiring.side_effect = RuntimeError
        out = await svc.list_output_wiring("cid")
        assert out == []

    async def test_wire_output(self):
        svc, _ = _build_service()
        out = await svc.wire_output("cid", "root")
        assert out["edge_id"] == "edge-1"
        svc._engine.wire_output.assert_awaited_once_with("cid", {"to": "root"})

    async def test_unwire_output(self):
        svc, _ = _build_service()
        out = await svc.unwire_output("cid", "edge-1")
        assert out is True

    async def test_unwire_output_sink(self):
        svc, _ = _build_service()
        out = await svc.unwire_output_sink("cid", "sink")
        assert out is True


# ── attach policies + runtime graph snapshot ──────────────────


class TestPoliciesAndSnapshot:
    async def test_attach_policies(self):
        svc, _ = _build_service()
        out = await svc.attach_policies("cid")
        assert "log" in out

    async def test_session_attach_policies(self):
        svc, _ = _build_service()
        # No graph in topology → returns baseline.
        svc._engine.get_graph = MagicMock(side_effect=KeyError("g"))
        out = await svc.session_attach_policies("g")
        assert "log" in out

    async def test_runtime_graph_snapshot(self):
        svc, _ = _build_service()
        out = await svc.runtime_graph_snapshot()
        assert "graphs" in out

    async def test_runtime_graph_snapshot_with_meta_lookup(self):
        svc, _ = _build_service()
        svc.set_runtime_graph_meta_lookup(lambda gid: {"name": "x"})
        out = await svc.runtime_graph_snapshot()
        assert "graphs" in out


# ── _normalize_command_args ──────────────────────────────────


class TestNormalizeCommandArgs:
    def test_none(self):
        assert svc_mod._normalize_command_args(None) == ""

    def test_str_passthrough(self):
        assert svc_mod._normalize_command_args("hi") == "hi"

    def test_dict_with_args_key(self):
        assert svc_mod._normalize_command_args({"args": "v"}) == "v"

    def test_dict_coerces_value_to_str(self):
        assert svc_mod._normalize_command_args({"args": 42}) == "42"

    def test_dict_key_equals_value(self):
        out = svc_mod._normalize_command_args({"k": "v", "n": "1"})
        assert "k=v" in out and "n=1" in out

    def test_other_coerces(self):
        assert svc_mod._normalize_command_args(123) == "123"


# ── add_creature on-node mismatch (line 549-554) ─────────────


class TestAddCreatureNodeMismatch:
    async def test_rejects_wrong_node(self):
        svc, _ = _build_service()
        with pytest.raises(ValueError, match="mismatches"):
            await svc.add_creature("config", on_node="worker-1")
