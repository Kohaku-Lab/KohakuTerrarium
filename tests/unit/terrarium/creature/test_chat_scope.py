"""``Creature.chat`` on real creatures: which turns' text a chat stream carries."""

import asyncio
from contextlib import aclosing

import pytest

from kohakuterrarium import Terrarium
from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.core.events import EventType, TriggerEvent
from kohakuterrarium.core.turn import ReplyCapture
from kohakuterrarium.modules.output.base import BaseOutputModule
from kohakuterrarium.modules.tool.base import BaseTool, ExecutionMode, ToolResult
from tests.helpers.models.fed_llm import FedLLM
from tests.helpers.waiting import wait_until


async def _text(stream) -> str:
    return "".join([chunk async for chunk in stream])


def _queued(creature, count: int = 1):
    return lambda: len(creature.agent._event_inbox) >= count


@pytest.fixture
async def engine(tmp_path):
    async with Terrarium(pwd=str(tmp_path)) as running:
        yield running


async def _add(engine, llm, *, startup: bool = True, tool_format: str = "native"):
    return await engine.add_creature(
        AgentConfig(
            name="probe",
            system_prompt="probe",
            include_hints_in_prompt=False,
            tool_format=tool_format,
            startup_trigger={"prompt": "BOOT"} if startup else None,
        ),
        creature_id="probe",
        llm=llm,
        io="headless",
    )


class _GateJob(BaseTool):
    """Background tool that waits for the test to open its gate."""

    tool_name = "job"
    description = "Work in the background."
    execution_mode = ExecutionMode.BACKGROUND

    def __init__(self) -> None:
        super().__init__()
        self.started = asyncio.Event()
        self.gate = asyncio.Event()

    def get_parameters_schema(self):
        return {"type": "object", "properties": {}}

    async def _execute(self, args, **kwargs):
        self.started.set()
        await self.gate.wait()
        return ToolResult(output="job result")


class _WaitForever(BaseTool):
    """Background tool that never completes."""

    tool_name = "wait"
    description = "Wait forever in the background."
    execution_mode = ExecutionMode.BACKGROUND

    def __init__(self) -> None:
        super().__init__()
        self.started = asyncio.Event()

    def get_parameters_schema(self):
        return {"type": "object", "properties": {}}

    async def _execute(self, args, **kwargs):
        self.started.set()
        await asyncio.Event().wait()
        return ToolResult(output="never")


class _Recorder(BaseOutputModule):
    """Record every text chunk written through the agent's output router."""

    def __init__(self) -> None:
        super().__init__()
        self.chunks: list[str] = []

    async def write(self, content: str) -> None:
        if content:
            self.chunks.append(content)


class TestReplyBehindAStartupTurn:
    @pytest.mark.parametrize("woken", [False, True])
    async def test_reply_has_no_startup_text(self, engine, woken):
        llm = FedLLM()
        boot = llm.feed("BOOT")
        creature = await _add(engine, llm)
        earlier = []
        if woken:
            boot.put_nowait(None)
            await creature.agent._startup_settled.wait()
            assert await _text(creature.chat("ORIGINAL")) == "<ORIGINAL>"
            await creature.stop()
            earlier = ["BOOT", "ORIGINAL"]
            boot = llm.feed("BOOT")
            await engine.wake(creature)
        await wait_until(lambda: llm.requests == [*earlier, "BOOT"])

        async with creature.attach() as everything:
            reply = asyncio.create_task(_text(creature.chat("NEW")))
            await wait_until(_queued(creature))
            for piece in ("boot ", "text", None):
                boot.put_nowait(piece)
            assert await asyncio.wait_for(reply, 10) == "<NEW>"
            seen = "".join(
                event.text
                for event in list(everything._queue._queue)
                if hasattr(event, "text")
            )
        assert llm.requests == [*earlier, "BOOT", "NEW"]
        assert seen == "boot text<NEW>"

    async def test_reply_ahead_of_the_startup_turn_has_no_startup_text(self, engine):
        llm = FedLLM()
        new = llm.feed("NEW")
        creature = await _add(engine, llm, startup=False)
        reply = asyncio.create_task(_text(creature.chat("NEW")))
        await wait_until(lambda: llm.requests == ["NEW"])
        creature.agent.config.startup_trigger = {"prompt": "BOOT"}
        boot = asyncio.create_task(creature.agent._fire_startup_trigger())
        await wait_until(_queued(creature))
        for piece in ("new ", "text", None):
            new.put_nowait(piece)
        assert await asyncio.wait_for(reply, 10) == "new text"
        await asyncio.wait_for(boot, 10)
        assert llm.requests == ["NEW", "BOOT"]

    async def test_stopping_while_the_message_waits_ends_an_empty_reply(self, engine):
        llm = FedLLM()
        boot = llm.feed("BOOT")
        creature = await _add(engine, llm)
        await wait_until(lambda: llm.requests == ["BOOT"])
        async with creature.attach() as everything:
            reply = asyncio.create_task(_text(creature.chat("NEW")))
            await wait_until(_queued(creature))
            boot.put_nowait("boot text")
            while not hasattr(await asyncio.wait_for(anext(everything), 10), "text"):
                pass
        await asyncio.wait_for(creature.stop(), 20)
        assert await asyncio.wait_for(reply, 10) == ""
        assert llm.requests == ["BOOT"]

    async def test_messages_waiting_together_each_get_the_whole_reply(self, engine):
        llm = FedLLM()
        boot = llm.feed("BOOT")
        creature = await _add(engine, llm)
        await wait_until(lambda: llm.requests == ["BOOT"])
        one = asyncio.create_task(_text(creature.chat("ONE")))
        await wait_until(_queued(creature))
        two = asyncio.create_task(_text(creature.chat("TWO")))
        await wait_until(_queued(creature, 2))
        boot.put_nowait("boot text")
        boot.put_nowait(None)
        replies = await asyncio.wait_for(asyncio.gather(one, two), 10)
        shared = llm.requests[-1]
        assert "ONE" in shared and "TWO" in shared
        assert len(llm.requests) == 2
        assert replies == [f"<{shared}>"] * 2


class TestOtherTurns:
    async def test_reply_behind_another_exclusive_turn_is_the_reply_only(self, engine):
        llm = FedLLM()
        other = llm.feed("OTHER")
        creature = await _add(engine, llm, startup=False)
        event = TriggerEvent(
            type=EventType.STARTUP, prompt_override="OTHER", stackable=False
        )
        running = asyncio.create_task(creature.agent.inject_event(event))
        await wait_until(lambda: llm.requests == ["OTHER"])
        reply = asyncio.create_task(_text(creature.chat("NEW")))
        await wait_until(_queued(creature))
        other.put_nowait("other text")
        other.put_nowait(None)
        assert await asyncio.wait_for(reply, 10) == "<NEW>"
        await asyncio.wait_for(running, 10)

    @pytest.mark.parametrize("gap", [0.0, 0.05, 0.15])
    async def test_message_joining_a_running_turn_gets_what_it_says_next(
        self, engine, gap
    ):
        llm = FedLLM()
        first = llm.feed("FIRST")
        creature = await _add(engine, llm, startup=False)
        seen: list[str] = []

        async def first_chat() -> str:
            chunks = []
            async for chunk in creature.chat("FIRST"):
                chunks.append(chunk)
                seen.append(chunk)
            return "".join(chunks)

        first_reply = asyncio.create_task(first_chat())
        await wait_until(lambda: llm.requests == ["FIRST"])
        first.put_nowait("before ")
        await wait_until(lambda: "".join(seen) == "before ")
        reply = asyncio.create_task(_text(creature.chat("JOIN")))
        await wait_until(_queued(creature))
        first.put_nowait("after ")
        await asyncio.sleep(gap)
        first.put_nowait("words")
        await asyncio.sleep(0)
        first.put_nowait(None)
        assert await asyncio.wait_for(reply, 10) == "after words\n\n<JOIN>"
        assert await asyncio.wait_for(first_reply, 10) == "before after words\n\n<JOIN>"
        assert llm.requests == ["FIRST", "JOIN"]

    async def test_message_to_a_paused_creature_waits_for_resume(self, engine):
        llm = FedLLM()
        creature = await _add(engine, llm, startup=False)
        creature.pause()
        assert await asyncio.wait_for(_text(creature.chat("LATER")), 10) == ""
        assert llm.requests == []
        creature.resume()
        await wait_until(lambda: llm.requests == ["LATER"])

    async def test_closing_the_stream_early_lets_the_turn_finish(self, engine):
        llm = FedLLM()
        new = llm.feed("NEW")
        creature = await _add(engine, llm, startup=False)
        new.put_nowait("first ")
        async with aclosing(creature.chat("NEW")) as stream:
            assert await asyncio.wait_for(anext(stream), 10) == "first "
        new.put_nowait("second")
        new.put_nowait(None)
        await wait_until(lambda: not creature.agent.is_processing)
        assert creature.agent.conversation_history[-1]["content"] == "first second"
        assert await _text(creature.chat("NEXT")) == "<NEXT>"

    async def test_command_reply_streams_live_and_without_startup_text(self, engine):
        llm = FedLLM()
        boot = llm.feed("BOOT")
        creature = await _add(engine, llm)
        await wait_until(lambda: llm.requests == ["BOOT"])
        for piece in ("boot ", "text", None):
            boot.put_nowait(piece)
        assert await asyncio.wait_for(_text(creature.chat("/help")), 10) == ""
        await creature.agent._startup_settled.wait()

        assert await _text(creature.chat("ASK")) == "<ASK>"
        again = llm.feed("ASK")
        async with aclosing(creature.chat("/regen")) as stream:
            again.put_nowait("live ")
            assert await asyncio.wait_for(anext(stream), 10) == "live "
            again.put_nowait("answer")
            again.put_nowait(None)
            assert await asyncio.wait_for(_text(stream), 10) == "answer"

    async def test_failed_admission_reaches_the_caller(self, engine):
        creature = await _add(engine, FedLLM(), startup=False)
        await creature.agent.stop()
        with pytest.raises(Exception, match="not running"):
            await asyncio.wait_for(_text(creature.chat("NEW")), 10)

    async def test_queued_chat_behind_exclusive_turn_with_background_job(self, engine):
        llm = FedLLM()
        other = llm.feed("OTHER")
        llm.replies["REQGO"] = "REPLY[/job][job/]"
        creature = await _add(engine, llm, startup=False, tool_format="bracket")
        job = _GateJob()
        creature.agent.add_tool(job)
        event = TriggerEvent(
            type=EventType.STARTUP, prompt_override="OTHER", stackable=False
        )
        running = asyncio.create_task(creature.agent.inject_event(event))
        await wait_until(lambda: llm.requests == ["OTHER"])
        other.put_nowait("OLD1")
        other.put_nowait("OLD2")
        reply = asyncio.create_task(_text(creature.chat("REQGO")))
        await wait_until(_queued(creature))
        other.put_nowait(None)
        await asyncio.wait_for(running, 10)
        assert await asyncio.wait_for(reply, 10) == "REPLY"
        await asyncio.wait_for(job.started.wait(), 10)
        assert creature.agent.executor.get_running_jobs()
        job.gate.set()

    async def test_endless_background_job_leaves_chat_at_turn_end(self, engine):
        llm = FedLLM()
        llm.replies["REQGO"] = "REPLY[/wait][wait/]"
        creature = await _add(engine, llm, startup=False, tool_format="bracket")
        job = _WaitForever()
        creature.agent.add_tool(job)
        assert await asyncio.wait_for(_text(creature.chat("REQGO")), 5) == "REPLY"
        await asyncio.wait_for(job.started.wait(), 5)

    async def test_background_completion_after_chat_stays_out_of_chats(self, engine):
        llm = FedLLM()
        llm.replies["REQGO"] = "REPLY[/job][job/]"
        llm.replies["job result"] = "BG-REPLY"
        creature = await _add(engine, llm, startup=False, tool_format="bracket")
        job = _GateJob()
        creature.agent.add_tool(job)
        recorder = _Recorder()
        creature.agent.output_router.add_secondary(recorder)
        assert await asyncio.wait_for(_text(creature.chat("REQGO")), 10) == "REPLY"
        await asyncio.wait_for(job.started.wait(), 10)
        job.gate.set()
        await wait_until(lambda: "BG-REPLY" in "".join(recorder.chunks))
        await wait_until(lambda: not creature.agent.is_processing)
        assert await asyncio.wait_for(_text(creature.chat("NEXT")), 10) == "<NEXT>"

    async def test_cancelled_joined_capture_closes(self, engine):
        llm = FedLLM()
        feed = llm.feed("FIRST")
        creature = await _add(engine, llm, startup=False)
        first = asyncio.create_task(_text(creature.chat("FIRST")))
        await wait_until(lambda: llm.requests == ["FIRST"])
        capture = ReplyCapture()
        joined = asyncio.create_task(
            creature.agent.inject_input("JOIN", pending_id="pid", capture=capture)
        )
        await wait_until(_queued(creature))
        assert creature.agent.cancel_pending("pid") is True
        feed.put_nowait("after ")
        feed.put_nowait(None)
        assert await asyncio.wait_for(first, 10) == "after "
        assert await asyncio.wait_for(joined, 5) is False
        assert capture.closed

    async def test_stop_ends_a_streaming_chat(self, engine):
        llm = FedLLM()
        feed = llm.feed("REQGO")
        creature = await _add(engine, llm, startup=False)
        seen: list[str] = []

        async def collect() -> str:
            chunks = []
            async for chunk in creature.chat("REQGO"):
                chunks.append(chunk)
                seen.append(chunk)
            return "".join(chunks)

        reply = asyncio.create_task(collect())
        await wait_until(lambda: llm.requests == ["REQGO"])
        feed.put_nowait("part ")
        await wait_until(lambda: "".join(seen) == "part ")
        await asyncio.wait_for(creature.stop(), 10)
        assert await asyncio.wait_for(reply, 10) == "part "

    async def test_interrupt_ends_a_streaming_chat_with_its_partial_text(self, engine):
        llm = FedLLM()
        feed = llm.feed("REQGO")
        creature = await _add(engine, llm, startup=False)
        seen: list[str] = []

        async def collect() -> str:
            chunks = []
            async for chunk in creature.chat("REQGO"):
                chunks.append(chunk)
                seen.append(chunk)
            return "".join(chunks)

        reply = asyncio.create_task(collect())
        await wait_until(lambda: llm.requests == ["REQGO"])
        feed.put_nowait("part ")
        await wait_until(lambda: "".join(seen) == "part ")
        creature.agent.interrupt()
        assert await asyncio.wait_for(reply, 10) == "part "

    async def test_woken_inject_files_startup_prompt_outside_turns(self, engine):
        llm = FedLLM()
        creature = await _add(engine, llm, startup=False)
        assert await _text(creature.chat("ORIGINAL")) == "<ORIGINAL>"
        creature.agent.config.startup_trigger = {"prompt": "BOOT"}
        boot = llm.feed("BOOT")
        boot.put_nowait("boot text")
        boot.put_nowait(None)
        await creature.stop()
        await engine.wake(creature)
        await creature.inject_input("NEW")
        await asyncio.wait_for(creature.agent._startup_settled.wait(), 10)
        assert llm.requests == ["ORIGINAL", "NEW", "BOOT"]
        origins = [
            (m.content, m.metadata.get("turn_index"), m.metadata.get("branch_id"))
            for m in creature.agent.controller.conversation.get_messages()
            if m.role == "user"
        ]
        assert origins == [
            ("ORIGINAL", 1, 1),
            ("NEW", 2, 1),
            ("BOOT", 0, 0),
        ]
