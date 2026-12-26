"""Making an answer anew, or changing a message, while the creature is busy."""

import asyncio
import contextlib
from contextlib import asynccontextmanager

import pytest

from kohakuterrarium.core.agent.history import clear_way
from kohakuterrarium.core.events import create_tool_complete_event
from kohakuterrarium.core.incoming.inbox import EventEnvelope
from kohakuterrarium.errors import (
    HistoryMutationConflictError,
    InvalidRequestError,
)
from kohakuterrarium.modules.tool.base import BaseTool, ExecutionMode, ToolResult
from kohakuterrarium.session.conversation.message_history import (
    replay_with_settled_tools,
)
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.testing.llm import ScriptedLLM
from tests.helpers.creatures.queued_turns import queued_turns
from tests.helpers.waiting import wait_until

CALL_JOB = "[/job][job/]"


class _Held(ScriptedLLM):
    """A model whose answer to ``held`` waits: until it is stopped or, when it is
    ``deaf``, for its release."""

    def __init__(self, script, *, held: str = "slow", deaf: bool = False) -> None:
        super().__init__(script)
        self.held, self.deaf = held, deaf
        self.begun, self.release = asyncio.Event(), asyncio.Event()

    async def chat(self, messages, **kwargs):
        if not self.begun.is_set() and self.held in str(messages[-1]):
            self.begun.set()
            while not self.release.is_set():
                try:
                    await self.release.wait()
                except asyncio.CancelledError:
                    if not self.deaf:
                        raise
            return
        async for piece in super().chat(messages, **kwargs):
            yield piece


class _Job(BaseTool):
    """Goes on in the background until its release."""

    tool_name = "job"
    description = "Work in the background."
    execution_mode = ExecutionMode.BACKGROUND

    def __init__(self) -> None:
        super().__init__()
        self.release, self.stopped = asyncio.Event(), asyncio.Event()

    async def _execute(self, args, **kwargs) -> ToolResult:
        try:
            await self.release.wait()
        except asyncio.CancelledError:
            self.stopped.set()
            raise
        return ToolResult(output="late result")


class _Compaction:
    """A compaction that runs; in its splice it has to be waited for."""

    def __init__(self, *, splices: bool = False) -> None:
        self.splices, self.over = splices, asyncio.Event()
        self.cancelled = 0

    @property
    def is_compacting(self) -> bool:
        return not self.over.is_set()

    async def cancel_compaction(self) -> bool:
        if self.is_compacting and self.splices:
            return False
        self.cancelled += self.is_compacting
        self.over.set()
        return True

    async def wait_for_current(self) -> None:
        await self.over.wait()


@asynccontextmanager
async def _busy(tmp_path, script, **how):
    """A creature whose second message, ``slow``, waits for its answer."""
    async with queued_turns(tmp_path, _Held(["zero", *script], **how)) as turns:
        turns.send("first")
        await turns.settle()
        turns.send("slow")
        await asyncio.wait_for(turns.llm.begun.wait(), 10)
        try:
            yield turns
        finally:
            turns.llm.release.set()


@contextlib.contextmanager
def _compacting(agent, compaction: _Compaction):
    manager, agent.compact_manager = agent.compact_manager, compaction
    try:
        yield compaction
    finally:
        compaction.over.set()
        agent.compact_manager = manager


def _said(agent, role: str) -> list[str]:
    messages = agent.controller.conversation.get_messages()
    return [one.get_text_content() for one in messages if one.role == role]


@pytest.mark.parametrize("own_turn", [False, True])
async def test_the_new_answer_comes_before_all_that_waits(tmp_path, own_turn):
    async with _busy(tmp_path, ["anew", "to the later one"]) as turns:
        agent = turns.agent
        turns.send("later")
        await wait_until(lambda: agent.has_pending_mid_turn_inputs)
        [waiting] = agent._event_inbox.envelopes()
        waiting.event.stackable = not own_turn
        await agent.regenerate_last_response(on_busy="clear")
        await turns.settle()
        assert _said(agent, "user") == ["first", "slow", "later"]
        assert _said(agent, "assistant") == ["zero", "anew", "to the later one"]
        assert not agent.is_processing


async def test_nothing_gets_a_turn_until_the_way_is_open_again(tmp_path):
    async with _busy(tmp_path, ["to the later one"]) as turns:
        agent = turns.agent
        with _compacting(agent, _Compaction(splices=True)):
            anew = asyncio.create_task(agent.regenerate_last_response(on_busy="clear"))
            await wait_until(lambda: not agent.in_turn)
            turns.send("later")
            await asyncio.sleep(0.05)
            assert not anew.done() and not agent.in_turn
            assert agent.has_pending_mid_turn_inputs
            # Who asked for it goes away: what waits gets its turn.
            anew.cancel()
            with pytest.raises(asyncio.CancelledError):
                await anew
        await turns.settle()
        assert _said(agent, "assistant")[-1] == "to the later one"


async def test_a_change_that_breaks_lets_the_next_turn_open(tmp_path, monkeypatch):
    async with _busy(tmp_path, ["to the later one"]) as turns:
        agent = turns.agent

        def breaks(*args, **kwargs):
            raise RuntimeError("the change broke")

        with monkeypatch.context() as patch:
            patch.setattr(agent, "_stage_rerun_envelope", breaks)
            with pytest.raises(RuntimeError, match="the change broke"):
                await agent.regenerate_last_response(on_busy="clear")
        turns.send("later")
        await turns.settle()
        assert _said(agent, "assistant")[-1] == "to the later one"


async def test_a_turn_that_does_not_end_refuses_and_goes_on(tmp_path, monkeypatch):
    monkeypatch.setattr(clear_way, "_SETTLE_TIMEOUT_S", 0.1)
    async with _busy(tmp_path, ["to the later one"], deaf=True) as turns:
        agent = turns.agent
        with pytest.raises(HistoryMutationConflictError) as refused:
            await agent.regenerate_last_response(on_busy="clear")
        assert refused.value.code == "turn_finishing"
        turns.llm.release.set()
        turns.send("later")
        await turns.settle()
        assert _said(agent, "assistant")[-1] == "to the later one"


async def test_a_pause_meanwhile_is_what_the_refusal_names(tmp_path):
    async with _busy(tmp_path, ["unused"]) as turns:
        agent = turns.agent
        with _compacting(agent, _Compaction(splices=True)) as compaction:
            anew = asyncio.create_task(agent.regenerate_last_response(on_busy="clear"))
            await wait_until(lambda: not agent.in_turn)
            agent.pause()
            compaction.over.set()
            with pytest.raises(HistoryMutationConflictError) as refused:
                await anew
        assert refused.value.code == "paused"
        agent.resume()


async def test_a_compaction_ends_at_once_unless_it_changes_the_conversation(
    tmp_path, monkeypatch
):
    async with _busy(tmp_path, ["one", "two"]) as turns:
        agent = turns.agent
        with _compacting(agent, _Compaction()) as compaction:
            await agent.regenerate_last_response(on_busy="clear")
            assert compaction.cancelled == 1
        with _compacting(agent, _Compaction(splices=True)) as compaction:
            anew = asyncio.create_task(agent.regenerate_last_response(on_busy="clear"))
            await asyncio.sleep(0.05)
            assert not anew.done()
            compaction.over.set()
            await anew
            assert compaction.cancelled == 0
        assert _said(agent, "assistant") == ["zero", "two"]

        monkeypatch.setattr(clear_way, "_COMPACT_SPLICE_TIMEOUT_S", 0.05)
        with _compacting(agent, _Compaction(splices=True)):
            with pytest.raises(HistoryMutationConflictError) as refused:
                await agent.regenerate_last_response(on_busy="clear")
        assert refused.value.code == "compaction_running"


async def test_a_compaction_that_the_end_of_the_turn_begins_is_ended_too(tmp_path):
    async with _busy(tmp_path, ["anew"]) as turns:
        agent = turns.agent
        manager, compaction = agent.compact_manager, _Compaction()
        let_go = agent._clear_up

        async def and_compacts(event, ending):
            await let_go(event, ending)
            if agent.compact_manager is manager:
                agent.compact_manager = compaction

        agent._clear_up = and_compacts
        try:
            await agent.regenerate_last_response(on_busy="clear")
        finally:
            agent.compact_manager = manager
        assert compaction.cancelled == 1
        assert _said(agent, "assistant") == ["zero", "anew"]


@pytest.mark.parametrize("over", [False, True], ids=["runs", "has ended"])
async def test_a_job_goes_with_the_turn_that_began_it(tmp_path, over):
    """What it would have brought is told to nobody, also when that waits already."""
    async with queued_turns(tmp_path, ["zero", CALL_JOB, "anew"]) as turns:
        agent, job = turns.agent, _Job()
        agent.add_tool(job)
        for text in ("first", "start it"):
            turns.send(text)
            await turns.settle()
        [call] = agent.model_calls.values()
        if over:
            agent.loop.hold("test")
            job.release.set()
            await wait_until(lambda: agent.has_pending_mid_turn_inputs)
        anew = asyncio.create_task(
            agent.regenerate_last_response(turn_index=2, on_busy="clear")
        )
        if over:
            await wait_until(lambda: not agent._event_inbox.has_event(_is_report))
            agent.loop.let_go("test")
        await asyncio.wait_for(anew, 10)
        await turns.settle()
        assert job.stopped.is_set() is not over
        assert call.job_id not in agent.model_calls
        assert _said(agent, "assistant") == ["zero", "anew"]
        assert "late result" not in str(turns.llm.last_messages)
        assert turns.llm.call_count == 3


def _is_report(event) -> bool:
    return event.type == "tool_complete"


async def test_the_end_of_a_job_of_an_earlier_turn_stays(tmp_path):
    async with _busy(tmp_path, ["anew"]) as turns:
        agent = turns.agent
        for job, turn in (("tool_1", 1), ("tool_2", 2)):
            end = create_tool_complete_event(job, f"end of {job}")
            end.context["spawned_in_turn"] = turn
            end.stackable = False
            agent._event_inbox.put(EventEnvelope(end))
        await agent.regenerate_last_response(turn_index=2, on_busy="clear")
        await turns.settle()
        said = "\n".join(_said(agent, "user"))
        assert "end of tool_1" in said and "end of tool_2" not in said


async def test_a_job_of_an_earlier_turn_outlives_a_change_behind_it(tmp_path):
    store = SessionStore(str(tmp_path / "session.kohakutr"))
    script = [CALL_JOB, "more it is", "edited reply", "heard"]
    async with queued_turns(tmp_path, script, store=store) as turns:
        agent, job = turns.agent, _Job()
        agent.add_tool(job)
        for text in ("run it", "more"):
            turns.send(text)
            await turns.settle()
        # Without asking to clear the way such a job is in it.
        with pytest.raises(HistoryMutationConflictError) as refused:
            await agent.regenerate_last_response()
        assert refused.value.code == "jobs_running"
        await agent.edit_and_rerun(1, "more (edited)", user_position=1, on_busy="clear")
        await turns.settle()
        assert not job.stopped.is_set() and len(agent.model_calls) == 1
        job.release.set()
        await wait_until(lambda: turns.llm.call_count == 4, timeout=10)
        await turns.settle()
        events = list(store.get_events(agent.config.name))
        # A later process reads its end once, and one answer to each call.
        messages = replay_with_settled_tools(events, branch_view=None)
        assert sum("late result" in str(one["content"]) for one in messages) == 1
        assert "more (edited)" in str(messages)
        answers = [one["tool_call_id"] for one in messages if one["role"] == "tool"]
        assert len(answers) == len(set(answers))
        [result] = [one for one in events if one["type"] == "tool_result"]
        assert "late result" in str(result["output"])


async def test_no_other_way_to_be_busy_is_known(tmp_path):
    async with queued_turns(tmp_path, ["fine"]) as turns:
        with pytest.raises(InvalidRequestError):
            await turns.agent.regenerate_last_response(on_busy="stop")
        with pytest.raises(InvalidRequestError):
            await turns.agent.edit_and_rerun(1, "x", on_busy="interrupt")
