"""Unit tests for :mod:`kohakuterrarium.terrarium.creature.host`."""

import asyncio

import pytest
import yaml

import kohakuterrarium.bootstrap.agent_init as agent_init
from kohakuterrarium.builtins.inputs.cli import CLIInput
from kohakuterrarium.builtins.inputs.none import NoneInput
from kohakuterrarium.builtins.outputs.none import NoneOutput
from kohakuterrarium.core.agent import Agent
from kohakuterrarium.core.config.load import AgentConfig, build_agent_config
from kohakuterrarium.core.environment import Environment
from kohakuterrarium.core.events import create_user_input_event
from kohakuterrarium.llm.profiles.backend_registry import package_backend
from kohakuterrarium.modules.plugin.base import BasePlugin
from kohakuterrarium.modules.trigger.base import BaseTrigger
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.studio.node.sessions.changing.rereading import is_at_work
from kohakuterrarium.terrarium.config import CreatureConfig
from kohakuterrarium.terrarium.creature.host import Creature, build_creature
from kohakuterrarium.terrarium.engine.engine import Terrarium
from kohakuterrarium.testing.llm import ScriptedLLM
from kohakuterrarium.testing.terrarium import _FakeAgent

from tests.helpers.waiting import wait_until
from tests.unit._fakes.package_backend import (
    install_harness_package,
    kt_home,  # noqa: F401
)


def _creature(*, name="alice", agent=None, **kw):
    return Creature(
        creature_id=kw.pop("creature_id", name),
        name=name,
        agent=agent or _FakeAgent(name=name),
        **kw,
    )


# ── build_creature: llm= instance injection (E5) ───────────────


def _config_shape(shape, tmp_path, controller):
    data = {
        "name": "child",
        "input": {"type": "none"},
        "output": {"type": "stdout"},
        "controller": controller,
    }
    if shape == "path":
        (tmp_path / "config.yaml").write_text(yaml.safe_dump(data), encoding="utf-8")
        return str(tmp_path)
    if shape == "agent_config":
        return build_agent_config(data, tmp_path)
    return CreatureConfig(name="child", config_data=data, base_dir=tmp_path)


class TestBuildCreatureFallbackLLM:
    @pytest.fixture
    def selectors(self, monkeypatch):
        seen = []

        def record(config, llm=None):
            seen.append(llm or config.llm_profile or config.model)
            return ScriptedLLM(["hi"])

        monkeypatch.setattr(agent_init, "create_llm_provider", record)
        return seen

    @pytest.mark.parametrize("shape", ["path", "agent_config", "creature_config"])
    def test_config_without_a_model_takes_the_fallback(
        self, shape, tmp_path, selectors
    ):
        config = _config_shape(shape, tmp_path, {})
        build_creature(config, io="none", fallback_llm="openai/parent")
        assert selectors == ["openai/parent"]

    @pytest.mark.parametrize("shape", ["path", "agent_config", "creature_config"])
    @pytest.mark.parametrize(
        "controller", [{"model": "own-model"}, {"llm": "openai/own"}]
    )
    def test_config_that_names_a_model_keeps_it(
        self, shape, controller, tmp_path, selectors
    ):
        config = _config_shape(shape, tmp_path, controller)
        build_creature(config, io="none", fallback_llm="openai/parent")
        assert selectors == list(controller.values())

    def test_explicit_llm_beats_the_fallback(self, tmp_path, selectors):
        config = _config_shape("path", tmp_path, {})
        build_creature(
            config, io="none", llm="openai/explicit", fallback_llm="openai/parent"
        )
        assert selectors == ["openai/explicit"]


# ── warm pause + kill markers (UXI-11) ─────────────────────────


class TestCreatureLifecycleMarkers:

    def test_get_status_reports_paused_and_killed(self):
        agent = _FakeAgent(name="w")
        agent._paused = True
        c = _creature(name="w", agent=agent)
        c._killed = True
        status = c.get_status()
        assert status["paused"] is True
        assert status["killed"] is True

    def test_get_status_reports_model_selection_flags(self, kt_home):
        install_harness_package(kt_home, locked_creature=True)
        io = {"input_module": NoneInput(), "output_module": NoneOutput()}
        external = Agent(AgentConfig(name="ext"), llm="fakeh/h-1", **io)
        status = _creature(name="ext", agent=external).get_status()
        assert status["creature_class"] == package_backend("fakeh").creature_class
        assert status["locked_backend"] == "fakeh"
        plain = Agent(AgentConfig(name="p"), llm=ScriptedLLM(["x"]), **io)
        status = _creature(name="p", agent=plain).get_status()
        assert (status["creature_class"], status["locked_backend"]) == (None, None)


# ── build_creature: io= modes (E12) ────────────────────────────


class TestBuildCreatureIOModes:
    def _write_cfg(self, tmp_path):
        # Config declares cli input + stdout output — the io= modes
        # must override what the config says.
        (tmp_path / "config.yaml").write_text(
            "name: iomodes\ninput:\n  type: none\noutput:\n  type: stdout\n",
            encoding="utf-8",
        )
        return str(tmp_path)

    def test_invalid_io_value_raises(self, tmp_path):
        with pytest.raises(ValueError, match="io= must be"):
            build_creature(self._write_cfg(tmp_path), io="quiet")


# ── build_creature: what the input shapes share and where they differ ──


_SHAPES = ("path", "agent_config", "member")


def _source(shape, folder, declared):
    """The same creature as a config folder, a loaded config, or a recipe member."""
    folder.mkdir(exist_ok=True)
    data = {
        "name": "Declared",
        "input": {"type": declared},
        "output": {"type": "none"},
    }
    (folder / "config.yaml").write_text(yaml.safe_dump(data), encoding="utf-8")
    if shape == "path":
        return str(folder)
    if shape == "agent_config":
        return build_agent_config(data, folder)
    return CreatureConfig(
        name="member",
        config_data=data,
        base_dir=folder,
        listen_channels=["in"],
        send_channels=["out"],
    )


class TestBuildCreatureShapes:
    @pytest.mark.parametrize(
        ("shape", "own_key", "given_key"),
        [
            ("path", "folder", "given"),
            ("agent_config", "Declared", "given"),
            ("member", "member", "member"),
        ],
    )
    def test_session_key(self, tmp_path, shape, own_key, given_key):
        source = _source(shape, tmp_path / "folder", "none")
        for creature_id, key in ((None, own_key), ("given", given_key)):
            environment = Environment()
            creature = build_creature(
                source,
                creature_id=creature_id,
                llm=ScriptedLLM(["x"]),
                environment=environment,
            )
            assert list(environment._sessions) == [key]
            assert creature.agent.session is environment.get_session(key)

    @pytest.mark.parametrize(
        ("shape", "io", "reads_the_terminal"),
        [
            ("path", None, True),
            ("path", "config", True),
            ("path", "none", False),
            ("agent_config", None, True),
            ("agent_config", "config", True),
            ("agent_config", "headless", False),
            ("member", None, False),
            ("member", "config", False),
        ],
    )
    def test_terminal_input(self, tmp_path, shape, io, reads_the_terminal):
        creature = build_creature(
            _source(shape, tmp_path / "folder", "cli"), llm=ScriptedLLM(["x"]), io=io
        )
        kind = CLIInput if reads_the_terminal else NoneInput
        assert type(creature.agent.input) is kind

    def test_identity_and_wiring(self, tmp_path):
        built = {
            shape: build_creature(
                _source(shape, tmp_path / "folder", "none"),
                llm=ScriptedLLM(["x"]),
                graph_id="g",
            )
            for shape in _SHAPES
        }
        names = {shape: creature.name for shape, creature in built.items()}
        assert names == {
            "path": "Declared",
            "agent_config": "Declared",
            "member": "member",
        }
        refs = {shape: creature.source_ref for shape, creature in built.items()}
        assert refs == {
            "path": str(tmp_path / "folder"),
            "agent_config": None,
            "member": None,
        }
        assert built["member"].listen_channels == ["in"]
        assert built["member"].send_channels == ["out"]
        for creature in built.values():
            assert creature.graph_id == "g"
            assert creature.injected_runtime == ("llm_provider",)
            assert "goal" in creature.agent.config.default_plugins


# ── start / stop ───────────────────────────────────────────────


class TestStartStop:

    async def test_only_explicit_start_clears_stop_intent(self):
        c = _creature()
        await c.start()
        await c.stop()
        assert c.stop_requested

        await c.start(requested=False)
        assert c.stop_requested
        await c.stop(requested=False)
        assert c.stop_requested

        await c.start()
        assert not c.stop_requested
        await c.stop()

    async def test_natural_idle_requires_no_turn_or_background_work(self):
        c = _creature()
        await c.start()
        c._running = False
        c.agent._running = False
        assert c.is_naturally_idle()

        c.agent._active_handles = {"direct": object()}
        assert not c.is_naturally_idle()
        c.agent._active_handles.clear()

        c.agent.is_processing = True
        assert not c.is_naturally_idle()

    async def test_a_creature_is_at_work_until_its_plugins_ended_the_turn(
        self, tmp_path
    ):
        """What a plugin keeps then is not there before."""
        ending, kept = asyncio.Event(), asyncio.Event()

        class Keeper(BasePlugin):
            name = "keeper"

            async def on_turn_end(self, event, interrupted):
                ending.set()
                await kept.wait()

        config = _config_shape("creature", tmp_path, {})
        async with Terrarium() as engine:
            one = await engine.add_creature(config, llm=ScriptedLLM(["Done."]))
            one.agent.plugins.register(Keeper())
            turn = asyncio.create_task(
                one.agent.inject_event(create_user_input_event("Hi"))
            )
            await asyncio.wait_for(ending.wait(), 10)
            assert is_at_work(one)
            kept.set()
            await turn
            await wait_until(lambda: not is_at_work(one))

    async def test_input_loop_exit_keeps_creature_message_eligible(self):
        # The creature-host _running flag flips when its _drive_input task
        # idles out, but the agent stays alive. is_running derives from status
        # (agent liveness), so the creature stays "idle" and message-eligible
        # rather than falsely reporting "not running" to group_send.
        c = _creature()
        await c.start()
        assert c.is_running is True
        c._running = False  # _drive_input idled out; agent still alive
        assert c.status == "idle"
        assert c.is_running is True

    async def test_failed_agent_start_rolls_back_partial_resources(self, tmp_path):
        class FailingTrigger(BaseTrigger):
            def __init__(self):
                super().__init__()
                self.stop_calls = 0

            async def _on_start(self):
                raise RuntimeError("startup failed")

            async def _on_stop(self):
                self.stop_calls += 1

            async def wait_for_trigger(self):
                await asyncio.Event().wait()

        (tmp_path / "config.yaml").write_text(
            "name: failing\ninput:\n  type: none\noutput:\n  type: none\n",
            encoding="utf-8",
        )
        creature = build_creature(
            str(tmp_path), llm=ScriptedLLM(["unused"]), io="headless"
        )
        trigger = FailingTrigger()
        await creature.agent.trigger_manager.add(
            trigger, trigger_id="failing", autostart=False
        )

        with pytest.raises(RuntimeError, match="startup failed"):
            await creature.start()

        assert trigger.is_running is False
        assert trigger.stop_calls == 1
        assert creature.agent.is_running is False
        assert creature.is_running is False
        assert creature.restoration_state == "added"

        await creature.stop()
        assert trigger.stop_calls == 1


# ── status ────────────────────────────────────────────────────


class TestStatus:

    def test_get_status_names_the_tools_that_are_turned_off(self):
        c = _creature()
        assert c.get_status()["disabled_tools"] == []
        c.agent.disabled_tools = frozenset({"search_history", "bash"})
        assert c.get_status()["disabled_tools"] == ["bash", "search_history"]

    def test_get_status_reads_session_id_without_scanning_events(
        self, tmp_path, monkeypatch
    ):
        store = SessionStore(tmp_path / "s.kohakutr")
        store.init_meta("sess-1", "agent", "cfg", str(tmp_path), ["alice"])
        store.append_event("alice", "user_input", {"content": "hi"})
        agent = _FakeAgent(name="alice")
        agent.attach_session_store(store)

        def _no_scan(*_a, **_kw):
            raise AssertionError("get_status must not scan event keys")

        monkeypatch.setattr(store, "discover_agents_from_events", _no_scan)
        monkeypatch.setattr(store, "load_meta", _no_scan)
        try:
            assert _creature(agent=agent).get_status()["session_id"] == "sess-1"
        finally:
            store.close(update_status=False)


# ── status enum (Creature.status) ────────────────────────────


class TestCreatureStatusEnum:
    """The ``status`` property replaces the broken ``running: bool``
    view used by ``group_status``. It must distinguish five lifecycle
    states; the old bool collapsed all of them into ``False`` once the
    input loop exited even on clean stop.
    """

    async def test_busy_when_processing_task_present(self):
        """A live ``Agent._processing_task`` should surface as ``busy``."""
        c = _creature()
        await c.start()

        async def loop_body():
            await asyncio.sleep(0.5)

        c.agent._processing_task = asyncio.create_task(loop_body())
        try:
            assert c.status == "busy"
        finally:
            c.agent._processing_task.cancel()
            try:
                await c.agent._processing_task
            except asyncio.CancelledError:
                pass
            c.agent._processing_task = None

    async def test_busy_clears_back_to_idle_when_task_done(self):
        """``_processing_task.done()`` → idle again, even if the task
        attribute hasn't been cleared yet (it's only nulled in the
        ``finally`` block of ``_process_event_with_controller``)."""
        c = _creature()
        await c.start()

        async def already_done():
            return None

        task = asyncio.create_task(already_done())
        await task
        c.agent._processing_task = task
        # Task is done — status must read idle, not busy.
        assert c.status == "idle"

    async def test_stopped_distinct_from_not_started(self):
        """The whole point of the new enum: stopped ≠ not_started.
        The old ``running: False`` could mean either."""
        fresh = _creature(name="fresh")
        cycled = _creature(name="cycled")
        await cycled.start()
        await cycled.stop()
        assert fresh.status == "not_started"
        assert cycled.status == "stopped"
        # They must be observably different.
        assert fresh.status != cycled.status

    async def test_error_when_input_loop_crashes(self):
        c = _creature()
        await c.start()

        async def boom():
            raise RuntimeError("input crash")

        task = asyncio.create_task(boom())
        try:
            await task
        except RuntimeError:
            pass
        c._on_input_task_done(task)
        # The agent itself may still report alive — the error state is
        # carried on the creature wrapper, not the agent.
        assert c.status == "error"

    async def test_restart_clears_prior_error(self):
        """A fresh ``start()`` must wipe stale error state — otherwise
        a creature that crashed once would be permanently un-recoverable."""
        c = _creature()
        await c.start()
        c._input_loop_error = RuntimeError("ancient history")
        # While alive but flagged as error, status should reflect error.
        assert c.status == "error"
        await c.stop()
        await c.start()
        # Error cleared, agent alive again.
        assert c._input_loop_error is None
        assert c.status == "idle"


# ── restoration barrier (design §6.5, Phase E) ────────────────


class _BarrierAgent(_FakeAgent):
    """Fake agent that exposes the ``_startup_settled`` observable."""

    def __init__(self, name="barrier"):
        super().__init__(name=name)
        self._startup_settled = asyncio.Event()


class TestRestorationBarrier:

    async def test_fresh_creature_reaches_ready_when_no_startup(self):
        # A fake agent with no startup-settle observable is treated as
        # settled at once — a session-less fresh creature is promptly ready.
        c = _creature()
        await c.start()
        await c.wait_restoration_ready()
        assert c.restoration_state == "restoration_ready"
        assert c.restoration_ready is True
        await c.stop()

    async def test_barrier_waits_for_startup_settlement(self):
        agent = _BarrierAgent()
        c = _creature(agent=agent)
        await c.start()
        await asyncio.sleep(0)  # let the barrier task reach the wait
        # Startup has not settled — the barrier is not crossed yet.
        assert c.restoration_state == "started"
        assert c.restoration_ready is False
        agent._startup_settled.set()
        await c.wait_restoration_ready()
        assert c.restoration_ready is True
        await c.stop()

    async def test_restart_rearms_barrier(self):
        agent = _BarrierAgent()
        c = _creature(agent=agent)
        await c.start()
        agent._startup_settled.set()
        await c.wait_restoration_ready()
        await c.stop()
        # Fresh cycle: the observable is re-cleared by agent.start(), so a
        # new barrier gates the second run.
        agent._startup_settled.clear()
        await c.start()
        await asyncio.sleep(0)
        assert c.restoration_ready is False
        agent._startup_settled.set()
        await c.wait_restoration_ready()
        assert c.restoration_ready is True
        await c.stop()


# ── inject_event (public creature ingress) ────────────────────


class TestInjectEvent:
    def _cfg(self, tmp_path):
        (tmp_path / "config.yaml").write_text(
            "name: injc\ninput:\n  type: none\noutput:\n  type: none\n",
            encoding="utf-8",
        )
        return str(tmp_path)

    async def test_rejects_when_stopped_not_silently(self, tmp_path):
        from kohakuterrarium.core.events import TriggerEvent

        c = build_creature(
            self._cfg(tmp_path), llm=ScriptedLLM(["never"]), io="headless"
        )
        # Never started — the event must not run.
        event = TriggerEvent(type="drive_ready", content="x", stackable=False)
        result = await c.inject_event(event, correlation_id="d-1")
        assert result.status == "rejected"
        assert result.correlation_id == "d-1"
        assert result.text == ""


class TestApplyCreatureName:
    """P0 regression pins — the display-name rename must follow onto
    every name-keyed recorder, INCLUDING a SessionOutput attached
    before the rename (the engine's autosession attaches during
    add_creature; events recorded under the stale config name are
    invisible to history reads, which use the display name)."""

    def _creature(self, agent_name="alice"):
        from types import SimpleNamespace

        session_output = SimpleNamespace(
            _agent_name=agent_name, _event_key_prefix=agent_name
        )
        agent = SimpleNamespace(
            config=SimpleNamespace(name=agent_name),
            executor=SimpleNamespace(_agent_name=agent_name),
            trigger_manager=SimpleNamespace(_agent_name=agent_name),
            compact_manager=SimpleNamespace(_agent_name=agent_name),
            subagent_manager=SimpleNamespace(_parent_name=agent_name),
            _session_output=session_output,
        )
        creature = SimpleNamespace(
            name=agent_name,
            agent=agent,
            config=SimpleNamespace(name=agent_name),
            config_name=agent_name,
        )
        return creature, session_output

    def test_runtime_rename_preserves_config_identity(self, tmp_path):
        from kohakuterrarium.terrarium.creature.host import apply_creature_name

        (tmp_path / "config.yaml").write_text(
            "name: swe\ninput:\n  type: none\noutput:\n  type: none\n",
            encoding="utf-8",
        )
        creature = build_creature(str(tmp_path), llm=ScriptedLLM(["ok"]), io="headless")

        apply_creature_name(creature, "warm-ember")

        assert creature.name == "warm-ember"
        assert creature.config_name == "swe"
        assert creature.config_ref == str(tmp_path)
        status = creature.get_status()
        assert status["name"] == "warm-ember"
        assert status["config_name"] == "swe"
        assert status["config_ref"] == str(tmp_path)
