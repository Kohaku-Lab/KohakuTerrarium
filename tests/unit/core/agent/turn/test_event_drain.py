"""Every event enters the inbox when it is produced and leaves it at the next
round boundary that may take it, where it is also shown."""

import asyncio
from types import SimpleNamespace

import pytest

from kohakuterrarium.bootstrap import agent_init
from kohakuterrarium.core.agent import Agent
from kohakuterrarium.core.channel import ChannelMessage, ChannelRegistry
from kohakuterrarium.core.config.types import AgentConfig, InputConfig, OutputConfig
from kohakuterrarium.core.events import (
    TriggerEvent,
    create_tool_complete_event,
)
from kohakuterrarium.modules.plugin.base import PluginContext
from kohakuterrarium.modules.tool.base import BaseTool, ExecutionMode, ToolResult
from kohakuterrarium.modules.trigger.base import BaseTrigger
from kohakuterrarium.modules.trigger.channel import ChannelTrigger
from kohakuterrarium.terrarium.channels.channels import (
    inject_channel_trigger,
    remove_channel_trigger,
)
from kohakuterrarium.terrarium.tools.deliver import deliver_direct
from kohakuterrarium.testing.llm import ScriptedLLM

from tests.helpers.creatures.shown import ShownInOrder

CALL = "[/slow]x=1[slow/]"


class _SlowTool(BaseTool):
    """A direct tool that runs until the test releases it."""

    def __init__(self):
        super().__init__()
        self.started = asyncio.Event()
        self.release = asyncio.Event()

    @property
    def tool_name(self):
        return "slow"

    @property
    def description(self):
        return "slow"

    @property
    def execution_mode(self):
        return ExecutionMode.DIRECT

    async def _execute(self, args, **kwargs):
        self.started.set()
        await self.release.wait()
        return ToolResult(output="slow done")


@pytest.fixture
async def busy(monkeypatch, tmp_path):
    """Build a started agent whose first round runs the slow tool."""
    made: list[Agent] = []

    async def build(*replies, start=True):
        llm = ScriptedLLM([CALL, *(replies or ("done",))])
        monkeypatch.setattr(
            agent_init, "create_llm_provider", lambda *a, **k: llm, raising=True
        )
        agent = Agent(
            AgentConfig(
                name="bob",
                llm_profile="openai/gpt-4-test",
                model="gpt-4",
                provider="openai",
                api_key_env="",
                system_prompt="You are a test agent.",
                include_tools_in_prompt=True,
                include_hints_in_prompt=False,
                tool_format="bracket",
                agent_path=tmp_path,
                input=InputConfig(type="none"),
                output=OutputConfig(type="stdout"),
            )
        )
        agent.shown = agent.output_router.default_output = ShownInOrder()
        agent.slow = _SlowTool()
        agent.registry.register_tool(agent.slow)
        agent.executor.register_tool(agent.slow)
        made.append(agent)
        if start:
            await agent.start()
        return agent

    yield build
    for agent in made:
        agent.slow.release.set()
        await agent.stop()


async def _hops(count=30):
    for _ in range(count):
        await asyncio.sleep(0)


async def _idle(agent):
    async with asyncio.timeout(10):
        while agent.is_processing:
            await asyncio.sleep(0.005)


async def _started(agent):
    await asyncio.wait_for(agent.slow.started.wait(), 10)


def _asked(agent, call):
    """The user-side text of one model call."""
    return "\n".join(
        str(m.get("content")) for m in agent.llm.call_log[call] if m["role"] == "user"
    )


def _direct(agent, sender, text):
    deliver_direct(
        SimpleNamespace(name=sender),
        SimpleNamespace(name="bob", agent=agent),
        text,
        "group_send",
    )


def _listen(agent, registry, channel="team"):
    return inject_channel_trigger(
        agent, subscriber_id="bob", channel_name=channel, registry=registry
    )


async def _say(channel, text, sender="alice"):
    await channel.send(ChannelMessage(sender=sender, content=text))


class TestChannelWiring:
    """A creature hears its channel from the moment it is wired."""

    async def test_a_message_sent_in_the_same_moment_is_read(self, busy):
        agent = await busy()
        agent.slow.release.set()
        registry = ChannelRegistry()
        channel = registry.get_or_create("team", "broadcast")
        _listen(agent, registry)
        await _say(channel, "right after the wiring")
        await _started(agent)
        await _idle(agent)
        assert "right after the wiring" in _asked(agent, 0)

    async def test_wiring_again_loses_and_repeats_nothing(self, busy):
        agent = await busy()
        registry, merged = ChannelRegistry(), ChannelRegistry()
        old = registry.get_or_create("team", "broadcast")
        new = merged.get_or_create("team", "broadcast")
        _listen(agent, registry)
        await _say(old, "apple")
        _listen(agent, registry)
        await _say(old, "berry")
        # The listener moves to the channel of another graph.
        _listen(agent, merged)
        await _say(new, "cherry")
        await _started(agent)
        await _say(new, "damson")
        await _hops()
        agent.slow.release.set()
        await _idle(agent)
        read = _asked(agent, agent.llm.call_count - 1)
        fruit = ("apple", "berry", "cherry", "damson")
        at = [read.index(text) for text in fruit]
        assert at == sorted(at)
        assert [read.count(text) for text in fruit] == [1] * 4
        assert (old.subscriber_count, new.subscriber_count) == (0, 1)

    async def test_a_message_sent_before_the_wire_is_cut_is_read(self, busy):
        agent = await busy()
        agent.slow.release.set()
        registry = ChannelRegistry()
        channel = registry.get_or_create("team", "broadcast")
        _listen(agent, registry)
        await _say(channel, "goodbye")
        remove_channel_trigger(agent, subscriber_id="bob", channel_name="team")
        await _say(channel, "too late")
        await _started(agent)
        await _idle(agent)
        read = _asked(agent, agent.llm.call_count - 1)
        assert "goodbye" in read and "too late" not in read
        assert channel.subscriber_count == 0

    async def test_a_creature_that_starts_later_reads_what_came_before(self, busy):
        agent = await busy(start=False)
        agent.slow.release.set()
        registry = ChannelRegistry()
        channel = registry.get_or_create("team", "broadcast")
        _listen(agent, registry)
        await _say(channel, "before the start")
        await _hops()
        await agent.start()
        await _started(agent)
        await _idle(agent)
        assert "before the start" in _asked(agent, 0)


class TestRoundBoundary:
    async def test_channel_messages_join_the_turn_their_trigger_opened(self, busy):
        agent = await busy()
        registry = ChannelRegistry()
        channel = registry.get_or_create("team", "broadcast")
        await agent.trigger_manager.add(
            ChannelTrigger("team", subscriber_id="bob", registry=registry), "ch"
        )
        await _hops()
        for text in ("one", "two", "three"):
            await channel.send(ChannelMessage(sender="alice", content=text))
            if text == "one":
                await _started(agent)
        await _hops()
        assert [env.event.content for env in agent._event_inbox.envelopes()] == [
            "two",
            "three",
        ]
        agent.slow.release.set()
        await _idle(agent)
        assert agent.llm.call_count == 2
        second = _asked(agent, 1)
        assert second.index("one") < second.index("two") < second.index("three")

    async def test_an_awaited_run_holds_back_only_its_own_sender(self, busy):
        agent = await busy("first answer", "run answer", "later answer")
        first = asyncio.create_task(agent.inject_input("start", source="web"))
        await _started(agent)
        run = asyncio.create_task(agent.run("the run", raise_on_error=False))
        await _hops()
        _direct(agent, "alice", "from alice")
        await agent.inject_event(create_tool_complete_event(job_id="j_1", content="ok"))
        await agent.inject_input("typed after the run", source="web")
        agent.slow.release.set()
        result = await asyncio.wait_for(run, 10)
        await first
        await _idle(agent)
        assert "from alice" in _asked(agent, 1) and "j_1" in _asked(agent, 1)
        assert "typed after" not in _asked(agent, 1)
        # The run keeps its own turn; the later line of its sender follows it.
        assert "typed after" not in _asked(agent, 2)
        assert result.text.startswith("run answer")
        assert "typed after the run" in _asked(agent, 3)

    async def test_a_drive_turn_takes_messages_between_its_rounds(self, busy):
        agent = await busy()
        turn = asyncio.create_task(
            agent.run_event(
                TriggerEvent(
                    type="drive_ready",
                    content="work",
                    context={"drive_id": "d1"},
                    stackable=False,
                )
            )
        )
        await _started(agent)
        _direct(agent, "alice", "a hint")
        assert await agent.inject_input("user hint", source="web") is False
        agent.slow.release.set()
        assert (await asyncio.wait_for(turn, 10)).status == "ok"
        assert agent.llm.call_count == 2
        assert "a hint" in _asked(agent, 1) and "user hint" in _asked(agent, 1)

    async def test_the_startup_turn_stays_alone(self, busy):
        agent = await busy("startup done", "answered")
        startup = asyncio.create_task(
            agent._process_event(
                TriggerEvent(type="startup", content="boot", stackable=False)
            )
        )
        await _started(agent)
        typed = asyncio.create_task(agent.inject_input("hello", source="web"))
        await _hops()
        agent.slow.release.set()
        await asyncio.wait_for(asyncio.gather(startup, typed), 10)
        assert "hello" not in _asked(agent, 1)
        assert "hello" in _asked(agent, 2)

    async def test_events_behind_an_own_turn_stay_in_the_inbox(self, busy):
        # Two events for turns of their own: while the first runs the second
        # is still queued, where it can be seen, edited and cancelled.
        agent = await busy("one done", "two done")
        turns = [
            asyncio.create_task(
                agent.inject_event(
                    TriggerEvent(type="alarm", content=text, stackable=False)
                )
            )
            for text in ("one", "two")
        ]
        await _started(agent)
        assert [env.event.content for env in agent._event_inbox.envelopes()] == ["two"]
        agent.slow.release.set()
        await asyncio.wait_for(asyncio.gather(*turns), 10)
        assert not agent._event_inbox

    async def test_an_event_that_arrives_while_the_turn_opens_is_in_its_first_call(
        self, busy
    ):
        agent = await busy()
        begin = agent._begin_batch

        async def begin_then_receive(events):
            await begin(events)
            _direct(agent, "alice", "just in time")

        agent._begin_batch = begin_then_receive
        turn = asyncio.create_task(agent.inject_input("start", source="web"))
        await _started(agent)
        assert "just in time" in _asked(agent, 0)
        agent.slow.release.set()
        await turn

    async def test_a_pending_move_leaves_what_came_after_it_for_the_new_folder(
        self, busy
    ):
        agent = await busy("in the old folder", "in the new folder")
        turn = asyncio.create_task(agent.inject_input("start", source="web"))
        await _started(agent)
        moved = asyncio.Event()
        _direct(agent, "alice", "before the move")
        await asyncio.sleep(0.05)
        agent.workspace.request_move(moved.wait)
        await asyncio.sleep(0.05)
        _direct(agent, "alice", "after the move")
        agent.slow.release.set()
        await turn
        await _hops()
        assert "before the move" in _asked(agent, 1)
        assert agent.llm.call_count == 2
        assert [w["preview"] for w in agent.waiting_events] == ["after the move"]
        agent.workspace.release_move()
        moved.set()
        await _idle(agent)
        assert "after the move" in _asked(agent, 2)

    async def test_a_message_sent_now_waits_for_a_pending_move(self, busy):
        agent = await busy("in the new folder")
        turn = asyncio.create_task(agent.inject_input("start", source="web"))
        await _started(agent)
        moved = asyncio.Event()
        agent.workspace.request_move(moved.wait)
        await agent.inject_input("now", source="web", pending_id="now")
        assert agent.interrupt(send_now="now")
        await turn
        await _hops()
        assert agent.llm.call_count == 1
        agent.workspace.release_move()
        moved.set()
        await _idle(agent)
        assert "now" in _asked(agent, 1)


class TestProducers:
    async def test_a_direct_message_is_queued_when_the_call_returns(self, busy):
        agent = await busy()
        turn = asyncio.create_task(agent.inject_input("start", source="web"))
        await _started(agent)
        _direct(agent, "alice", "now")
        assert len(agent._event_inbox) == 1
        agent.slow.release.set()
        await turn

    async def test_a_plugin_event_wakes_an_idle_agent(self, busy):
        agent = await busy()
        agent.slow.release.set()
        PluginContext(agent_name="bob", _host_agent=agent).inject_event(
            TriggerEvent(type="monitor", content="disk is full")
        )
        await _hops()
        await _idle(agent)
        assert "disk is full" in _asked(agent, 0)

    async def test_a_clock_restarts_after_the_turn_it_opened(self, busy):
        class Clock(BaseTrigger):
            waits_for_turn = True
            fired = 0

            async def wait_for_trigger(self):
                self.fired += 1
                if self.fired > 2:
                    await asyncio.Event().wait()
                return TriggerEvent(type="timer", content=f"tick {self.fired}")

        agent = await busy()
        clock = Clock()
        await agent.trigger_manager.add(clock, "clock")
        await _started(agent)
        await _hops()
        assert clock.fired == 1 and not agent._event_inbox
        agent.slow.release.set()
        await _idle(agent)

    async def test_a_clock_restarts_after_the_turn_it_joined(self, busy):
        """Else a turn whose rounds outlast the clock gets a new round for ever."""

        class Clock(BaseTrigger):
            waits_for_turn = True
            fired = 0

            async def wait_for_trigger(self):
                self.fired += 1
                return TriggerEvent(type="timer", content=f"tick {self.fired}")

        agent, clock = await busy(), Clock()
        turn = asyncio.create_task(agent.inject_input("start", source="web"))
        await _started(agent)
        await agent.trigger_manager.add(clock, "clock")
        await _hops()
        assert clock.fired == 1, "it waits for the running turn"
        agent.slow.release.set()
        await asyncio.wait_for(turn, 10)
        assert "tick 1" in _asked(agent, 1)
        await _hops()
        assert clock.fired > 1, "it goes on after the turn"
        await agent.trigger_manager.remove("clock")

    async def test_taking_a_clock_away_leaves_the_turn_it_joined(self, busy):
        class Clock(BaseTrigger):
            waits_for_turn = True

            async def wait_for_trigger(self):
                return TriggerEvent(type="timer", content="tick")

        agent = await busy("the answer")
        turn = asyncio.create_task(agent.run("start"))
        await _started(agent)
        await agent.trigger_manager.add(Clock(), "clock")
        await _hops()
        await agent.trigger_manager.remove("clock")
        agent.slow.release.set()
        result = await asyncio.wait_for(turn, 10)
        assert result.ok and "the answer" in result.text

    async def test_a_source_that_never_waits_cannot_stall_the_process(self, busy):
        class Always(BaseTrigger):
            fired = 0

            async def wait_for_trigger(self):
                self.fired += 1
                return TriggerEvent(type="tick", content="again")

        agent = await busy()
        always = Always()
        await agent.trigger_manager.add(always, "always")
        await _started(agent)
        fired = always.fired
        await _hops(200)
        assert always.fired == fired < 100
        await agent.trigger_manager.remove("always")


class TestShownWhereTaken:
    async def test_nothing_is_shown_inside_the_running_text(self, busy):
        agent = await busy("the answer")
        turn = asyncio.create_task(agent.inject_input("start", source="web"))
        await _started(agent)
        shown = agent.shown
        _direct(agent, "alice", "direct one")
        agent.trigger_manager._post_firing(
            "ch",
            TriggerEvent(
                type="channel_message",
                content="channel two",
                context={
                    "channel": "team",
                    "sender": "alice",
                    "raw_content": "channel two",
                },
            ),
        )
        await agent.inject_event(create_tool_complete_event(job_id="j_1", content="ok"))
        _direct(agent, "carol", "direct four")
        await _hops()
        kinds = ("wire_inbound", "trigger_fired", "background_result")
        assert shown.kinds(*kinds, "user_input_injected") == []
        assert shown.waiting()[-1] == [
            ("message", "alice", "direct one"),
            ("channel", "alice", "channel two"),
            ("job", "", "j[1]"),
            ("message", "carol", "direct four"),
        ]
        # A typed message moves the tool to the background: a boundary comes.
        await agent.inject_input("typed", source="web", pending_id="p1")
        await turn
        # In the order they arrived, before the text that answers them.
        assert shown.kinds(*kinds, "user_input_injected") == [
            "wire_inbound",
            "trigger_fired",
            "background_result",
            "wire_inbound",
            "user_input_injected",
        ]
        order = [kind for kind, _ in shown.order]
        last = order.index("user_input_injected")
        assert "the answer" in "".join(
            str(value) for kind, value in shown.order[last:] if kind == "text"
        )
        assert shown.waiting()[-1] == []

    async def test_an_idle_agent_publishes_no_waiting_list(self, busy):
        agent = await busy()
        agent.slow.release.set()
        _direct(agent, "alice", "hello")
        await _hops()
        await _idle(agent)
        assert agent.shown.waiting() == []
        assert agent.shown.kinds("wire_inbound") == ["wire_inbound"]

    async def test_a_paused_agent_shows_what_waits(self, busy):
        agent = await busy()
        agent.slow.release.set()
        agent.pause()
        _direct(agent, "alice", "later")
        await _hops()
        assert agent.shown.waiting() == [[("message", "alice", "later")]]
        assert [w["preview"] for w in agent.waiting_events] == ["later"]
        agent.resume()
        await _hops()
        await _idle(agent)
        assert agent.shown.waiting()[-1] == []

    async def test_edit_and_cancel_change_the_waiting_list(self, busy):
        agent = await busy()
        turn = asyncio.create_task(agent.inject_input("start", source="web"))
        await _started(agent)
        # A typed message would move the tool to the background at once.
        agent.loop.keep_way_clear(True)
        a = asyncio.create_task(agent.inject_input("a", source="web", pending_id="p1"))
        b = asyncio.create_task(agent.inject_input("b", source="web", pending_id="p2"))
        await _hops(4)
        agent.edit_pending("p1", "a2")
        agent.cancel_pending("p2")
        await _hops(2)
        waiting = agent.waiting_events
        assert [(w["id"], w["preview"], w["editable"]) for w in waiting] == [
            ("p1", "a2", True)
        ]
        agent.loop.keep_way_clear(False)
        agent.slow.release.set()
        await asyncio.wait_for(asyncio.gather(turn, a, b), 10)


async def test_a_stop_while_the_turn_opens_is_kept(busy):
    agent = await busy("after")
    show = agent.output_router.emit

    async def stop_on_input(event):
        await show(event)
        if event.type == "user_input" and event.content == "first":
            agent.interrupt()

    agent.output_router.emit = stop_on_input
    result = await asyncio.wait_for(agent.run("first"), 10)
    assert result.status == "interrupted" and result.interrupted_by_user
    assert agent.llm.call_count == 0
    assert not agent.slow.started.is_set()
    agent.slow.release.set()
    result = await asyncio.wait_for(agent.run("second"), 10)
    assert result.status == "ok" and agent.llm.call_count == 2
    asked = [m["content"] for m in agent.llm.call_log[0] if m["role"] == "user"]
    assert "first" in "\n".join(asked) and asked[-1].endswith("second")
