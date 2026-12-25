"""Unit tests for the ``persistent`` plugin package (state, hint, tool, command, plugin)."""

import asyncio
from types import SimpleNamespace

import pytest

from kohakuterrarium.builtins.plugins.persistent.command import PersistentCommand
from kohakuterrarium.builtins.plugins.persistent.hint import (
    INSTRUCTIONS,
    duration,
    runtime_hint,
    status_text,
    wake_message,
)
from kohakuterrarium.builtins.plugins.persistent import plugin as plugin_module
from kohakuterrarium.builtins.plugins.persistent.plugin import (
    PIN_KEY,
    STATE_KEY,
    WAKE_CONTEXT_KEY,
    PersistentPlugin,
)
from kohakuterrarium.builtins.plugins.persistent.state import (
    CONFIRM,
    FALLBACK,
    WAKE,
    PersistentState,
    Wake,
)
from kohakuterrarium.builtins.plugins.persistent.tool import TOOL_NAME
from kohakuterrarium.core.events import (
    EventType,
    TriggerEvent,
    create_user_input_event,
)
from kohakuterrarium.modules.plugin.base import PluginContext
from kohakuterrarium.modules.user_command.base import UserCommandContext

T0 = 1_800_000_000.0


class _Clock:
    def __init__(self) -> None:
        self.now = T0

    def __call__(self) -> float:
        return self.now


class _Lock:
    def __init__(self) -> None:
        self.held = False

    def locked(self) -> bool:
        return self.held


class _Jobs:
    def __init__(self) -> None:
        self.running: list = []

    def get_running_jobs(self) -> list:
        return list(self.running)


class _Agent:
    """The slice of an agent the plugin reaches: turn lock, jobs, event ingress."""

    def __init__(self) -> None:
        self._running = True
        self._processing_lock = _Lock()
        self.executor = _Jobs()
        self.subagent_manager = _Jobs()
        self.session_store = SimpleNamespace(state={})
        self.injected: list[TriggerEvent] = []
        self.idle_compaction = SimpleNamespace(wakes={})
        self.refreshed = 0
        self.arrived = asyncio.Event()

    def post_event(self, event: TriggerEvent) -> None:
        self.injected.append(event)
        self.arrived.set()

    def withdraw_queued(self, correlation_id: str) -> bool:
        return False

    def refresh_system_prompt(self) -> None:
        self.refreshed += 1


async def _loaded(agent: _Agent, clock: _Clock, **kwargs) -> PersistentPlugin:
    plugin = PersistentPlugin(clock=clock, busy_poll_s=0.005, **kwargs)
    await plugin.on_load(PluginContext(_host_agent=agent, _plugin_name="persistent"))
    return plugin


async def _next_wake(agent: _Agent) -> TriggerEvent:
    await asyncio.wait_for(agent.arrived.wait(), timeout=2)
    agent.arrived.clear()
    return agent.injected[-1]


async def _quiet(agent: _Agent, spell: float = 0.05) -> None:
    """Assert no wake arrives within ``spell`` seconds."""
    before = len(agent.injected)
    await asyncio.sleep(spell)
    assert len(agent.injected) == before


async def _turn(plugin, event, *, tools: int = 0, interrupted: bool = False) -> None:
    """Drive one turn's callbacks as the agent does."""
    await plugin.on_event(event)
    for _ in range(tools):
        await plugin.pre_tool_execute({}, tool_name="bash")
    await plugin.on_turn_end(event, interrupted)


async def test_a_wake_comes_soon_after_a_sleep(monkeypatch):
    monkeypatch.setattr(plugin_module, "LOOK_AGAIN_S", 0.01)
    agent, clock = _Agent(), _Clock()
    plugin = await _loaded(agent, clock)
    try:
        plugin.set_mode(True)
        (tool,) = plugin.contribute_tools()
        await tool.execute({"seconds": 3600, "note": "look at it"})
        await _quiet(agent)
        clock.now += 3 * 3600
        assert "look at it" in str((await _next_wake(agent)).content)
    finally:
        await plugin.on_unload()


class TestState:
    def test_round_trip_keeps_every_field(self):
        state = PersistentState(
            on=True,
            since=T0,
            paused=True,
            last_turn_end=T0 + 5,
            check_kind=FALLBACK,
            check_due=T0 + 9,
            wakes=[Wake("w1", T0 + 60, "check build", T0)],
        )
        assert PersistentState.from_dict(state.to_dict()) == state

    @pytest.mark.parametrize(
        "stored", [None, "on", [], {"wakes": [{"due": 1}]}, {"since": "soon"}]
    )
    def test_unreadable_data_yields_the_default(self, stored):
        assert PersistentState.from_dict(stored) == PersistentState()

    def test_next_due_is_the_earliest_of_wakes_and_check(self):
        state = PersistentState(wakes=[Wake("a", 50, "", 0), Wake("b", 20, "", 0)])
        assert state.next_due() == 20
        state.check_kind, state.check_due = CONFIRM, 5
        assert state.next_due() == 5
        state.clear_check()
        assert state.next_due() == 20
        assert PersistentState().next_due() is None


class TestHint:
    @pytest.mark.parametrize(
        "seconds,text",
        [(-3, "0s"), (45, "45s"), (720, "12m"), (7500, "2h 05m"), (273600, "3d 04h")],
    )
    def test_duration(self, seconds, text):
        assert duration(seconds) == text

    def test_runtime_hint_lists_time_wakes_and_jobs(self):
        state = PersistentState(
            on=True,
            since=T0 - 7500,
            last_turn_end=T0 - 720,
            wakes=[Wake("b", T0 + 600, "later", T0), Wake("a", T0 - 60, "late", T0)],
        )
        job = SimpleNamespace(job_id="job_1", type_name="bash", duration=2460)
        lines = runtime_hint(state, [job], T0).splitlines()
        assert lines[0].startswith("Now: ")
        assert lines[1] == "In persistent mode for: 2h 05m"
        assert lines[2] == "Since your last turn ended: 12m"
        assert lines[3] == "Pending wakes:"
        assert lines[4].endswith('(1m overdue): "late"')
        assert lines[5].endswith('(in 10m): "later"')
        assert lines[6:] == [
            "Running background jobs:",
            "- job_1 (bash): running for 41m",
        ]
        empty = runtime_hint(PersistentState(on=True, since=T0), [], T0)
        assert "Pending wakes: none" in empty
        assert "Running background jobs: none" in empty

    def test_wake_message_names_what_woke_the_agent(self):
        state = PersistentState(on=True, since=T0)
        due = [Wake("a", T0 - 180, "check build", T0 - 900)]
        woke = wake_message(WAKE, due, state, [], T0, 1800)
        assert "a wake you scheduled is due" in woke
        assert '(3m overdue): "check build"' in woke
        assert "say so in one line and stop" in wake_message(
            CONFIRM, [], state, [], T0, 1800
        )
        fallback = wake_message(FALLBACK, [], state, [], T0, 1800)
        assert fallback.startswith("Persistent mode: 30m passed with no wake")
        for text in (woke, fallback):
            assert "\n\nNow: " in text

    def test_status_text_covers_each_state(self):
        assert status_text(PersistentState(), T0) == "Persistent mode is off."
        state = PersistentState(on=True, since=T0 - 60)
        assert "is on (for 1m)" in status_text(state, T0)
        assert "Nothing is scheduled." in status_text(state, T0)
        state.check_kind, state.check_due = FALLBACK, T0 + 600
        assert "Next check in 10m." in status_text(state, T0)
        state.check_kind = CONFIRM
        assert "whether the task is finished" in status_text(state, T0)
        state.wakes = [Wake("a", T0 + 60, "x", T0)]
        state.paused = True
        text = status_text(state, T0)
        assert "Paused until your next message" in text and "1 wake pending" in text


class TestSwitch:
    async def test_off_by_default_costs_no_prompt_and_hides_the_tool(self):
        agent = _Agent()
        plugin = await _loaded(agent, _Clock())
        context = PluginContext(_host_agent=agent)
        assert plugin.get_prompt_content(context) is None
        visibility = plugin.get_tool_visibility(context)
        assert visibility.hidden_tools == frozenset({TOOL_NAME})
        assert visibility.allowed_tools is None
        assert visibility.allowed_subagents is None
        assert plugin._scheduler is None
        assert [tool.tool_name for tool in plugin.contribute_tools()] == [TOOL_NAME]
        # Turns while off schedule nothing.
        await _turn(plugin, create_user_input_event("hi"))
        await _quiet(agent)
        assert plugin.state == PersistentState()
        # A mode never switched on leaves nothing in the session.
        assert agent.session_store.state == {}

    async def test_on_adds_instructions_and_tool_and_survives_reload(self):
        agent, clock = _Agent(), _Clock()
        plugin = await _loaded(agent, clock)
        assert "is on" in plugin.set_mode(True)
        context = PluginContext(_host_agent=agent)
        assert plugin.get_prompt_content(context) == INSTRUCTIONS
        assert plugin.get_tool_visibility(context) is None
        assert agent.refreshed == 1
        # Switching to the state it is already in changes nothing.
        clock.now += 100
        plugin.set_mode(True)
        assert plugin.state.since == T0 and agent.refreshed == 1

        # A reload that finds the mode on puts it back in the prompt.
        reloaded = await _loaded(agent, clock)
        assert reloaded.state.on is True and reloaded.state.since == T0
        assert agent.refreshed == 2 and reloaded._scheduler is not None

        reloaded.schedule_wake(60, "x")
        assert reloaded.set_mode(False) == "Persistent mode is off."
        assert reloaded.state == PersistentState()
        assert (await _loaded(agent, clock)).state.on is False

    async def test_command_switches_and_reports(self):
        agent = _Agent()
        plugin = await _loaded(agent, _Clock())
        command = plugin.contribute_user_commands()["persistent"]
        assert isinstance(command, PersistentCommand)
        context = UserCommandContext(agent=agent)
        assert (await command.execute("", context)).output == "Persistent mode is off."
        assert "is on" in (await command.execute(" ON ", context)).output
        assert plugin.state.on is True
        assert "is on" in (await command.execute("status", context)).output
        assert (await command.execute("off", context)).output.endswith("is off.")
        assert plugin.state.on is False
        assert "Usage" in (await command.execute("maybe", context)).error


class TestWakeTool:
    async def test_schedules_and_validates(self):
        agent, clock = _Agent(), _Clock()
        plugin = await _loaded(agent, clock)
        (tool,) = plugin.contribute_tools()

        refused = await tool.execute({"seconds": 60, "note": "x"})
        assert "Persistent mode is off" in refused.error

        plugin.set_mode(True)
        for args, error in [
            ({"seconds": "soon", "note": "x"}, "must be a number"),
            ({"seconds": 0, "note": "x"}, "greater than 0"),
            ({"note": "x"}, "must be a number"),
            ({"seconds": 5, "note": "  "}, "note is required"),
        ]:
            assert error in (await tool.execute(args)).error
        assert plugin.state.wakes == []

        first = await tool.execute({"seconds": 600, "note": "check build"})
        assert "(in 10m). 1 wake(s) pending" in first.output
        second = await tool.execute({"seconds": "30", "note": "poll"})
        assert "2 wake(s) pending" in second.output
        assert [(w.due, w.note) for w in plugin.state.wakes] == [
            (T0 + 600, "check build"),
            (T0 + 30, "poll"),
        ]
        stored = agent.session_store.state
        assert len(next(iter(stored.values()))["wakes"]) == 2


class TestScheduling:
    async def test_wake_fires_when_due_with_the_runtime_hint(self):
        agent, clock = _Agent(), _Clock()
        plugin = await _loaded(agent, clock)
        plugin.set_mode(True)
        turn = create_user_input_event("build it")
        await plugin.on_event(turn)
        plugin.schedule_wake(600, "check build")
        plugin.schedule_wake(3600, "check deploy")
        await plugin.on_turn_end(turn, False)
        await _quiet(agent)

        clock.now += 660
        plugin.schedule_wake(7200, "nudge the scheduler")
        event = await _next_wake(agent)
        assert event.type == EventType.TIMER
        assert event.context[WAKE_CONTEXT_KEY] == WAKE
        assert '(1m overdue): "check build"' in event.content
        assert "Since your last turn ended: 11m" in event.content
        assert '"check deploy"' in event.content
        assert [w.note for w in plugin.state.wakes] == [
            "check deploy",
            "nudge the scheduler",
        ]
        assert event.notice.activity == "trigger_fired"
        assert event.notice.detail == "[persistent] wake"
        assert event.notice.metadata["trigger_id"] == "persistent"

    async def test_a_due_wake_is_queued_for_the_running_turn(self):
        agent, clock = _Agent(), _Clock()
        plugin = await _loaded(agent, clock)
        plugin.set_mode(True)
        plugin.schedule_wake(10, "x")
        agent._processing_lock.held = True
        clock.now += 20
        plugin.schedule_wake(900, "y")
        assert '"x"' in (await _next_wake(agent)).content
        assert [wake.note for wake in plugin.state.wakes] == ["y"]

    async def test_a_check_waits_for_an_idle_agent(self):
        agent, clock = _Agent(), _Clock()
        plugin = await _loaded(agent, clock)
        plugin.set_mode(True)
        agent._processing_lock.held = True
        await _turn(plugin, create_user_input_event("do the task"), tools=1)
        await _quiet(agent)
        agent._processing_lock.held = False
        assert (await _next_wake(agent)).context[WAKE_CONTEXT_KEY] == CONFIRM

    async def test_a_stopped_agent_is_not_woken(self):
        agent, clock = _Agent(), _Clock()
        plugin = await _loaded(agent, clock)
        plugin.set_mode(True)
        agent._running = False
        plugin.schedule_wake(1, "x")
        clock.now += 5
        plugin.schedule_wake(900, "y")
        await _quiet(agent)
        agent._running = True
        await _next_wake(agent)

    async def test_quiet_turn_end_asks_once_then_settles(self):
        agent, clock = _Agent(), _Clock()
        plugin = await _loaded(agent, clock)
        plugin.set_mode(True)
        await _turn(plugin, create_user_input_event("do the task"), tools=2)
        confirm = await _next_wake(agent)
        assert confirm.context[WAKE_CONTEXT_KEY] == CONFIRM
        assert "say so in one line and stop" in confirm.content

        # The agent keeps working in the confirmation turn: it is asked again.
        await _turn(plugin, confirm, tools=1)
        again = await _next_wake(agent)
        assert again.context[WAKE_CONTEXT_KEY] == CONFIRM

        # It answers without doing anything: nothing more is scheduled.
        await _turn(plugin, again)
        await _quiet(agent)
        assert plugin.state.check_kind == "" and plugin.state.on is True

        # A sub-agent dispatch counts as work too.
        await plugin.on_event(again)
        await plugin.pre_subagent_run("dig", name="explore")
        await plugin.on_turn_end(again, False)
        assert (await _next_wake(agent)).context[WAKE_CONTEXT_KEY] == CONFIRM

    async def test_a_scheduled_wake_replaces_the_confirmation(self):
        agent, clock = _Agent(), _Clock()
        plugin = await _loaded(agent, clock)
        plugin.set_mode(True)
        turn = create_user_input_event("do the task")
        await plugin.on_event(turn)
        plugin.schedule_wake(600, "check")
        await plugin.on_turn_end(turn, False)
        await _quiet(agent)
        assert plugin.state.check_kind == ""

    async def test_background_work_gets_the_fixed_fallback_wake(self):
        agent, clock = _Agent(), _Clock()
        plugin = await _loaded(agent, clock)
        plugin.set_mode(True)
        agent.executor.running = [
            SimpleNamespace(job_id="job_9", type_name="bash", duration=5)
        ]
        turn = create_user_input_event("run the long build")
        await _turn(plugin, turn, tools=1)
        assert (plugin.state.check_kind, plugin.state.check_due) == (
            FALLBACK,
            T0 + 1800,
        )
        await _quiet(agent)

        clock.now += 1801
        plugin._changed.set()
        fallback = await _next_wake(agent)
        assert fallback.context[WAKE_CONTEXT_KEY] == FALLBACK
        assert "30m passed with no wake scheduled" in fallback.content
        assert "- job_9 (bash): running for 5s" in fallback.content

        # Still running after the check: the next fallback is a full interval on.
        await _turn(plugin, fallback)
        assert plugin.state.check_due == clock.now + 1800
        # A turn that starts for any reason withdraws the pending fallback.
        await plugin.on_event(TriggerEvent(type="tool_complete", content="done"))
        assert plugin.state.check_kind == ""

    async def test_interrupt_pauses_until_the_users_next_turn(self):
        agent, clock = _Agent(), _Clock()
        plugin = await _loaded(agent, clock)
        plugin.set_mode(True)
        turn = create_user_input_event("do the task")
        await plugin.on_event(turn)
        plugin.schedule_wake(60, "check")
        await plugin.on_turn_end(turn, True)
        assert plugin.state.paused is True
        clock.now += 120
        plugin._changed.set()
        await _quiet(agent)
        assert "Paused until your next message" in plugin.status()

        # A turn the user did not start leaves it paused.
        await _turn(plugin, TriggerEvent(type="tool_complete", content="done"))
        assert plugin.state.paused is True
        await _quiet(agent)

        back = create_user_input_event("carry on")
        await plugin.on_event(back)
        assert plugin.state.paused is False
        await plugin.on_turn_end(back, False)
        assert '(1m overdue): "check"' in (await _next_wake(agent)).content

    async def test_a_turn_a_plugin_stopped_pauses_too(self):
        agent, clock = _Agent(), _Clock()
        plugin = await _loaded(agent, clock)
        plugin.set_mode(True)
        turn = create_user_input_event("do the task")
        turn.context["turn_stopped"] = "the same call was refused 10 times"
        await _turn(plugin, turn, tools=1)
        assert plugin.state.paused is True
        await _quiet(agent)

    async def test_interrupt_while_idle_pauses_pending_wakes(self):
        agent, clock = _Agent(), _Clock()
        plugin = await _loaded(agent, clock)
        await plugin.on_interrupt()
        assert plugin.state.paused is False
        plugin.set_mode(True)
        plugin.schedule_wake(60, "check")
        # While a turn runs, its own end decides: the callback may arrive late.
        agent._processing_lock.held = True
        await plugin.on_interrupt()
        assert plugin.state.paused is False
        agent._processing_lock.held = False
        await plugin.on_interrupt()
        assert plugin.state.paused is True
        clock.now += 120
        plugin._changed.set()
        await _quiet(agent)

    async def test_overdue_wake_fires_after_reload_and_stop_cancels(self):
        agent, clock = _Agent(), _Clock()
        first = await _loaded(agent, clock)
        first.set_mode(True)
        first.schedule_wake(600, "check build")
        # Whoever asks what the agent waits for hears of it while it is planned.
        wakes_at = agent.idle_compaction.wakes["persistent"]
        assert wakes_at() == T0 + 600
        await first.on_agent_stop()
        assert wakes_at() is None
        clock.now += 4200
        await _quiet(agent)

        resumed = await _loaded(agent, clock)
        await resumed.on_agent_start()
        event = await _next_wake(agent)
        assert '(1h 00m overdue): "check build"' in event.content
        assert resumed.state.wakes == []
        await resumed.on_unload()
        resumed.on_disable()
        assert resumed._scheduler is None

    async def test_compaction_pins_the_status_and_off_unpins_it(self, monkeypatch):
        agent, clock = _Agent(), _Clock()
        pins: dict[str, tuple] = {}
        monkeypatch.setattr(
            PluginContext,
            "pin_message",
            lambda self, key, role, content: pins.__setitem__(key, (role, content)),
        )
        monkeypatch.setattr(
            PluginContext, "unpin_message", lambda self, key: pins.pop(key, None)
        )
        plugin = await _loaded(agent, clock)
        await plugin.on_compact_end("summary", 10)
        assert pins == {}
        plugin.set_mode(True)
        plugin.schedule_wake(600, "check build")
        clock.now += 60
        await plugin.on_compact_end("summary", 10)
        role, content = pins[PIN_KEY]
        assert role == "user"
        assert content.startswith("Persistent mode status when the context was")
        assert '(in 9m): "check build"' in content
        plugin.set_mode(False)
        assert pins == {}

    async def test_a_store_attached_later_is_adopted_in_either_direction(self):
        agent, clock = _Agent(), _Clock()
        saved = agent.session_store
        on_elsewhere = await _loaded(agent, clock)
        on_elsewhere.set_mode(True)
        on_elsewhere.schedule_wake(600, "check build")
        await on_elsewhere.on_unload()

        # Loaded before any store exists: off, then the store shows up holding
        # an on state, and the next look adopts it and refreshes the prompt.
        agent.session_store = None
        plugin = await _loaded(agent, clock)
        assert plugin.state.on is False and plugin._scheduler is None
        agent.session_store = saved
        refreshed = agent.refreshed
        assert plugin.get_prompt_content(PluginContext()) == INSTRUCTIONS
        assert agent.refreshed == refreshed
        assert [w.note for w in plugin.state.wakes] == ["check build"]
        assert plugin._scheduler is not None
        clock.now += 660
        plugin._changed.set()
        assert "check build" in (await _next_wake(agent)).content
        await plugin.on_unload()

        # The other direction: the mode is switched on with no store, and an
        # empty store attached afterwards receives it.
        agent.session_store = None
        fresh = await _loaded(agent, clock)
        fresh.set_mode(True)
        empty = SimpleNamespace(state={})
        agent.session_store = empty
        assert "is on" in fresh.status()
        assert next(iter(empty.state.values()))["on"] is True
        await fresh.on_unload()

    def test_switching_on_outside_a_loop_starts_no_scheduler(self):
        plugin = PersistentPlugin(clock=_Clock())
        assert "is on" in plugin.set_mode(True)
        assert plugin._scheduler is None

    async def test_unbound_plugin_keeps_state_in_memory(self):
        plugin = PersistentPlugin(clock=_Clock())
        assert plugin.set_mode(True).startswith("Persistent mode is on")
        assert plugin._busy() is True
        assert plugin._running_jobs() == []
        assert plugin.get_tool_visibility(PluginContext()) is None
        plugin.set_mode(False)
        assert plugin._scheduler is None
        assert plugin.get_tool_visibility(PluginContext()).hidden_tools == {TOOL_NAME}
        assert STATE_KEY == "state"
