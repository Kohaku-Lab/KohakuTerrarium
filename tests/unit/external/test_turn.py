"""``external/turn.py``: harness turns inside the agent's event consumer."""

import asyncio
from pathlib import Path

import pytest

import kohakuterrarium as kt
from kohakuterrarium.errors import TurnError
from kohakuterrarium.core.conversation.slips import WORKING_SLIP
from kohakuterrarium.core.events import TriggerEvent
from kohakuterrarium.core.memory.model import USER
from kohakuterrarium.core.memory.render import PLAIN
from kohakuterrarium.core.memory.store import notes_of
from kohakuterrarium.core.turn import ReplyCapture
from kohakuterrarium.external.turn import IMAGE_OMITTED
from kohakuterrarium.modules.plugin.base import BasePlugin
from kohakuterrarium.testing.external import ScriptedExternalCreature

from tests.unit.external.conftest import build, events_of, until

PNG = "data:image/png;base64,iVBORw0KGgo="


class Plain(ScriptedExternalCreature):
    """Only ``converse``: every other interface takes the core default."""

    interfaces = frozenset({"converse"})


class WithTriggers(ScriptedExternalCreature):
    interfaces = frozenset({"converse", "triggers"})


class GatedSteer(ScriptedExternalCreature):
    """Park ``steer`` until the test releases it."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.steer_started = asyncio.Event()
        self.steer_gate = asyncio.Event()

    async def steer(self, inputs):
        self.steer_started.set()
        await self.steer_gate.wait()


@kt.tool
async def slow(seconds: float = 30.0) -> str:
    """Sleep."""
    await asyncio.sleep(seconds)
    return "slept"


class LLMHookCounter(BasePlugin):
    name = "llm_hook_counter"

    def __init__(self):
        super().__init__()
        self.calls: list[str] = []

    async def pre_llm_call(self, messages, **kwargs):
        self.calls.append("pre_llm_call")

    async def post_llm_call(self, *args, **kwargs):
        self.calls.append("post_llm_call")

    async def pre_tool_execute(self, args, **kwargs):
        self.calls.append(f"pre_tool_execute:{kwargs.get('tool_name')}")


class TestInputs:
    async def test_user_text_reaches_run_turn_and_the_transcript(self):
        creature, out = build(turns=[[("text", "hello")]])
        async with creature:
            result = await creature.run("hi there")
        assert result.text == "hello"
        [[item]] = creature.received
        assert (item.text, item.kind, item.source) == (
            "hi there",
            "user_input",
            "programmatic",
        )
        assert creature.conversation_history[-2:] == [
            {"role": "user", "content": "hi there"},
            {"role": "assistant", "content": "hello"},
        ]
        assert out.processing_starts == 1 and out.processing_ends == 1

    async def test_images_pass_only_when_declared(self):
        content = [
            {"type": "text", "text": "look"},
            {"type": "image_url", "image_url": {"url": PNG}},
        ]
        full, _ = build()
        async with full:
            await full.run(content)
        [[item]] = full.received
        assert item.text == "look" and [p.url for p in item.images] == [PNG]

        plain, _ = build(Plain)
        async with plain:
            await plain.run(content)
        [[item]] = plain.received
        assert item.images == ()
        assert item.text == f"look\n{IMAGE_OMITTED}"
        mirrored = plain.conversation_history[-2]["content"]
        assert "image_url" not in str(mirrored)

    async def test_a_given_file_is_named_with_a_place_the_harness_can_open(self):
        file = {"name": "notes.txt", "content": "a list of birds"}
        creature, _ = build(Plain)
        async with creature:
            await creature.run(
                [{"type": "text", "text": "read"}, {"type": "file", "file": file}]
            )
            [[item]] = creature.received
            head, place = item.text.split("\nPath: ", 1)
            assert head == "read\nAttached file: notes.txt"
            assert Path(place).read_text("utf-8") == "a list of birds"
            mirrored = creature.conversation_history[-2]["content"]
            assert mirrored[-1]["file"]["name"] == "notes.txt"

    async def test_channel_message_is_formatted_like_the_controller_without_triggers(
        self,
    ):
        event = TriggerEvent(
            type="channel_message",
            content="ping",
            context={"channel": "news", "sender": "bob", "raw_content": "ping"},
        )
        plain, _ = build(Plain)
        async with plain:
            await plain.inject_event(event)
        [[item]] = plain.received
        assert item.text == "[channel_message] ping"
        assert (item.channel, item.sender, item.kind) == (
            "news",
            "bob",
            "channel_message",
        )

        raw, _ = build(WithTriggers)
        async with raw:
            await raw.inject_event(
                TriggerEvent(
                    type="channel_message",
                    content="ping",
                    context={"channel": "news", "sender": "bob", "raw_content": "ping"},
                )
            )
        [[item]] = raw.received
        assert item.text == "ping" and item.channel == "news"

    async def test_an_event_with_nothing_to_say_does_not_run_the_harness(self):
        creature, _ = build()
        async with creature:
            await creature.inject_event(TriggerEvent(type="tool_complete", content=""))
        assert creature.received == []


class TestMidTurnInput:
    async def test_steer_receives_input_inside_the_running_turn(self, store):
        creature, _ = build(turns=[[("wait",), ("text", "done")]])
        creature.attach_session_store(store)
        async with creature:
            turn = asyncio.create_task(creature.run("first"))
            await until(lambda: creature._external_turn_active)
            assert await creature.inject_input("more") is False
            await until(lambda: creature.steered)
            creature.release()
            result = await turn
        assert [i.text for i in creature.steered[0]] == [f"{WORKING_SLIP}\n\nmore"]
        mirrored = creature.controller.conversation.to_messages(slips=True)
        assert f"{WORKING_SLIP}\n\nmore" in [m["content"] for m in mirrored]
        assert len(creature.received) == 1 and result.text == "done"
        injected = [e for e in events_of(store) if e["type"] == "user_input_injected"]
        assert [e["content"] for e in injected] == ["more"]

    async def test_a_message_sent_alone_is_not_joined_by_the_queue(self):
        creature, _ = build(turns=[[("wait",)], [("text", "b")], [("text", "a")]])
        async with creature:
            turn = asyncio.create_task(creature.run("first"))
            await until(lambda: creature._external_turn_active)
            creature._steer_task.cancel()
            waiting = [
                asyncio.create_task(creature.inject_input(text, pending_id=text))
                for text in ("a", "b")
            ]
            await until(lambda: len(creature._event_inbox) == 2)
            creature.interrupt(send_now="b")
            await until(lambda: len(creature.received) == 3)
            creature.release()
            await asyncio.gather(turn, *waiting)
        assert [items[-1].text.split("\n")[-1] for items in creature.received] == [
            "first",
            "b",
            "a",
        ]

    async def test_cancelled_steer_closes_the_claimed_capture(self):
        creature, _ = build(GatedSteer, turns=[[("wait",), ("text", "done")]])
        async with creature:
            turn = asyncio.create_task(creature.run("first"))
            await until(lambda: creature._external_turn_active)
            capture = ReplyCapture()
            assert await creature.inject_input("more", capture=capture) is False
            await until(lambda: creature.steer_started.is_set())
            creature.release()
            await turn
            assert capture.closed

    async def test_without_steer_input_waits_for_the_next_turn(self):
        creature, _ = build(Plain, turns=[[("wait",), ("text", "a")], [("text", "b")]])
        async with creature:
            turn = asyncio.create_task(creature.run("first"))
            await until(lambda: creature._external_turn_active)
            await creature.inject_input("second")
            await asyncio.sleep(0.05)
            assert len(creature.received) == 1
            creature.release()
            await turn
            await until(lambda: len(creature.received) == 2)
        assert [[i.text for i in t] for t in creature.received] == [
            ["first"],
            ["second"],
        ]


class TestInterrupt:
    async def test_declared_interrupt_asks_the_harness_to_stop(self):
        creature, out = build(turns=[[("wait",), ("text", "late")]])
        async with creature:
            turn = asyncio.create_task(creature.run("go"))
            await until(lambda: creature._external_turn_active)
            creature.interrupt()
            result = await turn
        assert "interrupt" in creature.calls
        assert result.interrupted_by_user is True
        assert "late" not in result.text
        assert "interrupt" in out.activity_types()

    @pytest.mark.parametrize("kind", [ScriptedExternalCreature, Plain])
    async def test_a_stop_while_the_turn_opens_does_not_run_the_harness(self, kind):
        creature, _ = build(kind)
        async with creature:
            show = creature.output_router.emit

            async def stop_on_input(event):
                await show(event)
                if event.type == "user_input" and event.content == "one":
                    creature.interrupt()

            creature.output_router.emit = stop_on_input
            first = await creature.run("one")
            second = await creature.run("two")
        assert first.interrupted_by_user and second.text == "echo: two"
        assert [[item.text for item in turn] for turn in creature.received] == [["two"]]

    async def test_without_interrupt_the_turn_ends_when_the_harness_ends(self):
        creature, out = build(Plain, turns=[[("wait",), ("text", "late")]])
        async with creature:
            turn = asyncio.create_task(creature.run("go"))
            await until(lambda: creature._external_turn_active)
            creature.interrupt()
            await asyncio.sleep(0.05)
            assert not turn.done()
            creature.release()
            result = await turn
        assert "interrupt" not in creature.calls
        assert result.interrupted_by_user is True
        assert result.text == "late"

    async def test_interrupt_cancels_the_kt_tool_the_harness_awaits(self):
        creature, out = build(
            turns=[[("tool", "slow", {}), ("text", "after")]], tools=()
        )
        creature.add_tool(slow)
        async with creature:
            turn = asyncio.create_task(creature.run("go"))
            await until(lambda: bool(creature.host._jobs))
            creature.interrupt()
            await turn
        [tool_result] = creature.results
        assert tool_result.is_error and tool_result.metadata["interrupted"] is True
        [error] = out.of("tool_error")
        assert error["final_state"] == "interrupted"


class TestFailures:
    async def test_a_raising_harness_reports_and_the_creature_stays_usable(self):
        creature, out = build(turns=[[("text", "part"), ("raise", "boom")]])
        async with creature:
            with pytest.raises(TurnError, match="boom"):
                await creature.run("one")
            second = await creature.run("two")
        [error] = out.of("processing_error")
        assert error["error"] == "boom"
        assert second.text == "echo: two"
        assert creature.conversation_history[-4]["content"] == "one"

    async def test_end_turn_error_is_reported_and_later_output_dropped(self):
        creature, out = build(
            turns=[[("text", "a"), ("end", "error", "rate limited"), ("text", "b")]]
        )
        async with creature:
            with pytest.raises(TurnError, match="rate limited"):
                await creature.run("x")
        [error] = out.of("processing_error")
        assert error["error_type"] == "ExternalHarnessError"
        assert creature.host.turn_end_reason == "error"
        assert creature.conversation_history[-1] == {
            "role": "assistant",
            "content": "a",
        }


class TestKTLoopNeverRuns:
    async def test_llm_hooks_never_fire_and_tool_hooks_do(self):
        counter = LLMHookCounter()
        creature, _ = build(turns=[[("tool", "add", {"a": 1})]], plugins=[counter])
        creature.add_tool(kt.tool(lambda a: str(a), name="add", description="Add."))
        async with creature:
            await creature.run("x")
        assert counter.calls == ["pre_tool_execute:add"]
        assert creature.llm.last_tool_calls == []

    async def test_output_wiring_text_is_the_harness_text(self):
        creature, _ = build(turns=[[("text", "wired "), ("text", "reply")]])
        async with creature:
            await creature.run("x")
        assert creature._last_turn_text == ["wired reply"]


class TestSlips:
    async def test_the_harness_hears_note_changes_and_the_notes_after_its_compaction(
        self,
    ):
        heard = []

        async def step(creature, inputs):
            heard.append(inputs[0].text)
            await creature.host.emit_text("fine")

        async def compacting(creature, inputs):
            heard.append(inputs[0].text)
            await creature.host.emit_activity("compact_done", {"detail": "c"})

        creature, _ = build(turns=[[step], [compacting], [step], [step]])
        async with creature:
            await creature.run("one")
            notes_of(creature).write("plan", "SHIP", USER)
            await creature.run("two")
            await creature.run("three")
            await creature.run("four")
        assert heard[0] == "one" and heard[3] == "four"
        assert "The user changed your memory" in heard[1] and heard[1].endswith("two")
        assert heard[2].startswith(PLAIN) and "SHIP" in heard[2]
