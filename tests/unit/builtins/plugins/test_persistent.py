"""When persistent mode wakes a creature, and when it must stay quiet.

Switching it on, waking, an interruption and a restart are a journey in
``tests/integration/creature/test_modules.py``; here are the cases beside that road.
"""

import asyncio
from types import SimpleNamespace

import pytest

from kohakuterrarium.builtins.plugins.persistent.hint import (
    INSTRUCTIONS,
    duration,
    runtime_hint,
    status_text,
)
from kohakuterrarium.builtins.plugins.persistent import plugin as plugin_module
from kohakuterrarium.builtins.plugins.persistent.plugin import (
    PIN_KEY,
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
    await asyncio.wait_for(agent.arrived.wait(), timeout=10)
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


@pytest.fixture
async def at_work():
    """An agent with the mode on, its clock and the plugin."""
    agent, clock = _Agent(), _Clock()
    plugin = await _loaded(agent, clock)
    plugin.set_mode(True)
    yield agent, clock, plugin
    await plugin.on_unload()


@pytest.mark.parametrize(
    "stored", [None, "on", [], {"wakes": [{"due": 1}]}, {"since": "soon"}]
)
def test_a_state_nobody_can_read_is_off(stored):
    assert PersistentState.from_dict(stored) == PersistentState()


@pytest.mark.parametrize(
    "seconds,text",
    [(-3, "0s"), (45, "45s"), (720, "12m"), (7500, "2h 05m"), (273600, "3d 04h")],
)
def test_duration(seconds, text):
    assert duration(seconds) == text


def test_what_the_agent_and_the_user_read():
    wakes = [Wake("b", T0 + 600, "later", T0), Wake("a", T0 - 60, "late", T0)]
    state = PersistentState(
        on=True, since=T0 - 7500, last_turn_end=T0 - 720, wakes=wakes
    )
    job = SimpleNamespace(job_id="job_1", type_name="bash", duration=2460)
    lines = runtime_hint(state, [job], T0).splitlines()
    assert lines[1:4] == [
        "In persistent mode for: 2h 05m",
        "Since your last turn ended: 12m",
        "Pending wakes:",
    ]
    assert lines[4].endswith('(1m overdue): "late"')
    assert lines[5].endswith('(in 10m): "later"')
    assert lines[7] == "- job_1 (bash): running for 41m"

    assert status_text(PersistentState(), T0) == "Persistent mode is off."
    state = PersistentState(on=True, since=T0 - 60)
    for change, said in [
        ({}, "is on (for 1m)"),
        ({"check_kind": FALLBACK, "check_due": T0 + 600}, "Next check in 10m."),
        ({"check_kind": CONFIRM}, "whether the task is finished"),
        ({"wakes": wakes[:1]}, "1 wake pending"),
        ({"paused": True}, "Paused until your next message"),
    ]:
        vars(state).update(change)
        assert said in status_text(state, T0)


async def test_the_switch_is_kept_in_the_session():
    agent, clock = _Agent(), _Clock()
    plugin = await _loaded(agent, clock)
    await _turn(plugin, create_user_input_event("hi"))
    await _quiet(agent)
    assert agent.session_store.state == {}, "never used, nothing kept"

    command = plugin.contribute_user_commands()["persistent"]
    context = UserCommandContext(agent=agent)
    assert "is on" in (await command.execute(" ON ", context)).output
    clock.now += 100
    assert "is on" in (await command.execute("on", context)).output
    assert plugin.state.since == T0, "it was on already"
    assert "Usage" in (await command.execute("maybe", context)).error

    reloaded = await _loaded(agent, clock)
    assert reloaded.state.on and reloaded.state.since == T0
    assert (await command.execute("off", context)).output.endswith("is off.")
    assert not (await _loaded(agent, clock)).state.on


async def test_the_tool_schedules_what_it_can_read():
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
    await tool.execute({"seconds": 600, "note": "check build"})
    second = await tool.execute({"seconds": "30", "note": "poll"})
    assert "2 wake(s) pending" in second.output
    # A session that is opened again has both.
    kept = (await _loaded(agent, clock)).state
    assert [(w.due - T0, w.note) for w in kept.wakes] == [
        (600, "check build"),
        (30, "poll"),
    ]
    assert kept.next_due() == T0 + 30


async def test_a_wake_comes_soon_after_a_sleep(at_work, monkeypatch):
    monkeypatch.setattr(plugin_module, "LOOK_AGAIN_S", 0.01)
    agent, clock, plugin = at_work
    (tool,) = plugin.contribute_tools()
    await tool.execute({"seconds": 3600, "note": "look at it"})
    await _quiet(agent)
    clock.now += 3 * 3600
    assert "look at it" in str((await _next_wake(agent)).content)


async def test_a_due_wake_is_given_and_the_others_stay(at_work):
    agent, clock, plugin = at_work
    turn = create_user_input_event("build it")
    await plugin.on_event(turn)
    plugin.schedule_wake(600, "check build")
    plugin.schedule_wake(3600, "check deploy")
    await plugin.on_turn_end(turn, False)
    await _quiet(agent)
    clock.now += 660
    # A running turn takes a wake too.
    agent._processing_lock.held = True
    plugin.schedule_wake(7200, "third")
    event = await _next_wake(agent)
    assert (event.type, event.context[WAKE_CONTEXT_KEY]) == (EventType.TIMER, WAKE)
    assert '(1m overdue): "check build"' in event.content
    assert "Since your last turn ended: 11m" in event.content
    assert [w.note for w in plugin.state.wakes] == ["check deploy", "third"]
    assert event.notice.detail == "[persistent] wake"


async def test_who_worked_is_asked_and_who_only_answered_is_left_alone(at_work):
    agent, _clock, plugin = at_work
    # Asked when idle, not while a turn runs.
    agent._processing_lock.held = True
    await _turn(plugin, create_user_input_event("do the task"), tools=2)
    await _quiet(agent)
    agent._processing_lock.held = False
    confirm = await _next_wake(agent)
    assert confirm.context[WAKE_CONTEXT_KEY] == CONFIRM
    await _turn(plugin, confirm, tools=1)
    again = await _next_wake(agent)
    await _turn(plugin, again)
    await _quiet(agent)
    assert plugin.state.on and plugin.state.check_kind == ""
    # The work of a sub-agent is work.
    await plugin.on_event(again)
    await plugin.pre_subagent_run("dig", name="explore")
    await plugin.on_turn_end(again, False)
    assert (await _next_wake(agent)).context[WAKE_CONTEXT_KEY] == CONFIRM


async def test_work_in_the_background_is_looked_at_after_a_while(at_work):
    agent, clock, plugin = at_work
    job = SimpleNamespace(job_id="job_9", type_name="bash", duration=5)
    agent.executor.running = [job]
    await _turn(plugin, create_user_input_event("run the long build"), tools=1)
    await _quiet(agent)
    clock.now += 1801
    plugin._changed.set()
    fallback = await _next_wake(agent)
    assert fallback.context[WAKE_CONTEXT_KEY] == FALLBACK
    assert "30m passed with no wake scheduled" in fallback.content
    assert "- job_9 (bash): running for 5s" in fallback.content
    await _turn(plugin, fallback)
    assert plugin.state.check_due == clock.now + 1800
    # A turn that starts for any reason takes the place of the look.
    await plugin.on_event(TriggerEvent(type="tool_complete", content="done"))
    assert plugin.state.check_kind == ""


@pytest.mark.parametrize("stopped", ["in a turn", "by a plugin", "while idle"])
async def test_a_stop_holds_every_wake_until_the_user_writes(at_work, stopped):
    agent, clock, plugin = at_work
    turn = create_user_input_event("do the task")
    await plugin.on_event(turn)
    plugin.schedule_wake(60, "check")
    if stopped == "by a plugin":
        turn.context["turn_stopped"] = "the same call was refused 10 times"
    if stopped == "while idle":
        # During a turn the end of the turn decides.
        agent._processing_lock.held = True
        await plugin.on_interrupt()
        assert not plugin.state.paused
        agent._processing_lock.held = False
    await plugin.on_turn_end(turn, stopped == "in a turn")
    if stopped == "while idle":
        await plugin.on_interrupt()
    clock.now += 120
    plugin._changed.set()
    # A turn the user did not start leaves it paused.
    await _turn(plugin, TriggerEvent(type="tool_complete", content="done"))
    await _quiet(agent)
    assert plugin.state.paused
    back = create_user_input_event("carry on")
    await _turn(plugin, back)
    assert '(1m overdue): "check"' in (await _next_wake(agent)).content


async def test_an_agent_that_does_not_run_is_woken_when_it_does(at_work):
    agent, clock, plugin = at_work
    agent._running = False
    plugin.schedule_wake(600, "check build")
    # Whoever asks what the agent waits for hears of it while it is planned.
    wakes_at = agent.idle_compaction.wakes["persistent"]
    assert wakes_at() == T0 + 600
    clock.now += 4200
    plugin._changed.set()
    await _quiet(agent)
    await plugin.on_agent_stop()
    assert wakes_at() is None
    agent._running = True
    await _quiet(agent)
    await plugin.on_agent_start()
    assert '(1h 00m overdue): "check build"' in (await _next_wake(agent)).content


async def test_a_compaction_keeps_the_schedule_in_sight(at_work, monkeypatch):
    _agent, clock, plugin = at_work
    pins: dict[str, str] = {}
    monkeypatch.setattr(
        PluginContext, "pin_message", lambda _s, key, _r, text: pins.update({key: text})
    )
    monkeypatch.setattr(PluginContext, "unpin_message", lambda _s, key: pins.pop(key))
    plugin.schedule_wake(600, "check build")
    clock.now += 60
    await plugin.on_compact_end("summary", 10)
    assert '(in 9m): "check build"' in pins[PIN_KEY]
    plugin.set_mode(False)
    await plugin.on_compact_end("summary", 10)
    assert pins == {}


async def test_a_session_that_comes_later_is_taken_up_in_either_direction(at_work):
    agent, clock, plugin = at_work
    plugin.schedule_wake(600, "check build")
    await plugin.on_unload()
    saved, agent.session_store = agent.session_store, None

    # It holds a mode that is on.
    late = await _loaded(agent, clock)
    assert not late.state.on
    agent.session_store = saved
    assert late.get_prompt_content(PluginContext()) == INSTRUCTIONS
    clock.now += 660
    late._changed.set()
    assert "check build" in (await _next_wake(agent)).content
    await late.on_unload()

    # It is empty and the mode is on already.
    agent.session_store = None
    first = await _loaded(agent, clock)
    first.set_mode(True)
    agent.session_store = SimpleNamespace(state={})
    assert "is on" in first.status()
    assert (await _loaded(agent, clock)).state.on
    await first.on_unload()


def test_it_can_be_switched_on_before_anything_runs():
    plugin = PersistentPlugin(clock=_Clock())
    assert plugin.set_mode(True).startswith("Persistent mode is on")
    assert plugin.get_tool_visibility(PluginContext()) is None
    plugin.set_mode(False)
    assert plugin.get_tool_visibility(PluginContext()).hidden_tools == {TOOL_NAME}
