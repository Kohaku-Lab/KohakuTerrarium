"""How the calls of a model end when their turn is stopped or goes on without them."""

import asyncio

import pytest

from kohakuterrarium.core.compact.splice import is_real_user_message
from kohakuterrarium.core.conversation.elide import TOOL_FEEDBACK_KIND
from kohakuterrarium.modules.output.base import BaseOutputModule
from kohakuterrarium.modules.tool.base import BaseTool, ToolResult
from kohakuterrarium.testing.llm import ScriptedLLM, ScriptEntry
from tests.helpers.creatures.queued_turns import queued_turns
from tests.helpers.waiting import wait_until

ENDS = ("tool_done", "tool_error")


class _Quick(BaseTool):
    """Ends at once."""

    tool_name = "quick"
    description = "End at once."

    async def _execute(self, args, **kwargs):
        return ToolResult(output="the quick result")


class _Work(BaseTool):
    """Works until its release, and ends as ``when_stopped`` says when it is stopped."""

    tool_name = "work"
    description = "Work for a while."

    def __init__(self, when_stopped: str = "cancelled") -> None:
        super().__init__()
        self.when_stopped = when_stopped
        self.started, self.release = asyncio.Event(), asyncio.Event()
        self.cleared_up = asyncio.Event()
        self.cleared_up.set()

    async def _execute(self, args, **kwargs):
        self.started.set()
        try:
            await self.release.wait()
        except asyncio.CancelledError:
            await self.cleared_up.wait()
            if self.when_stopped == "done":
                return ToolResult(output="done all the same")
            if self.when_stopped == "error":
                raise ValueError("a fault of its own") from None
            raise
        return ToolResult(output="the whole result")


class _Shown(BaseOutputModule):
    """Keeps the activities that are shown."""

    def __init__(self) -> None:
        super().__init__()
        self.kinds: list[str] = []

    async def write(self, content: str) -> None:
        """Only activities matter here."""

    def on_activity(self, activity_type: str, detail: str) -> None:
        self.kinds.append(activity_type)

    def ends(self) -> int:
        return sum(kind in ENDS for kind in self.kinds)


def _calls(native: bool, *names: str) -> ScriptEntry:
    """An answer that calls these tools, as calls of the service or in its text."""
    if native:
        return ScriptEntry(match="go", calls=[(name, {}) for name in names])
    return ScriptEntry("".join(f"[/{name}][{name}/]" for name in names), match="go")


def _add(agent, *tools: BaseTool) -> _Shown:
    for one in tools:
        agent.add_tool(one)
    shown = _Shown()
    agent.output_router.add_secondary(shown)
    return shown


@pytest.mark.parametrize("native", [True, False])
@pytest.mark.parametrize(
    "when_stopped, told",
    [
        ("done", "done all the same"),
        ("error", "a fault of its own"),
        ("cancelled", "nterrupted"),
    ],
)
async def test_each_call_of_a_stopped_turn_is_told_once_as_it_ended(
    tmp_path, native, when_stopped, told
):
    llm = ScriptedLLM([_calls(native, "quick", "work"), ScriptEntry("Fine.")])
    tool_format = "native" if native else "bracket"
    async with queued_turns(tmp_path, llm, tool_format=tool_format) as turns:
        agent, work = turns.agent, _Work(when_stopped)
        shown = _add(agent, _Quick(), work)
        turns.send("go")
        await asyncio.wait_for(work.started.wait(), 10)
        await wait_until(lambda: shown.ends() == 1)
        # Stopped twice, the second time while it clears up.
        work.cleared_up.clear()
        agent.interrupt()
        await asyncio.sleep(0)
        agent.interrupt()
        work.cleared_up.set()
        await turns.settle()
        await agent.run("and now", timeout=10)

        assert shown.ends() == 2
        request = llm.call_log[-1]
        messages = agent.controller.conversation.get_messages()
        if native:
            results = [one for one in request if one["role"] == "tool"]
            assert [one["tool_call_id"] for one in results] == ["call-1-0", "call-1-1"]
            assert "the quick result" in results[0]["content"]
            assert told in results[1]["content"]
        else:
            feedback = [
                one
                for one in messages
                if one.metadata.get("kind") == TOOL_FEEDBACK_KIND
            ]
            # What tools say is not taken for words of the user.
            assert not any(is_real_user_message(one) for one in feedback)
            jobs = [job for one in feedback for job in one.metadata["job_ids"]]
            assert sorted(job.split("_")[0] for job in jobs) == ["quick", "work"]
        for words in ("the quick result", told):
            assert sum(words in str(one["content"]) for one in request) == 1


@pytest.mark.parametrize("reports", [True, False])
async def test_a_call_that_went_on_outlives_the_stop_of_its_turn(tmp_path, reports):
    llm = ScriptedLLM(
        [_calls(True, "work", "gate"), ScriptEntry("Heard.", match="whole result")]
    )
    async with queued_turns(tmp_path, llm, tool_format="native") as turns:
        agent, work = turns.agent, _Work()
        work.config.notify_controller_on_background_complete = reports
        _add(agent, work)
        await turns.start("go")
        await asyncio.wait_for(work.started.wait(), 10)
        [job] = [one for one in agent.model_calls if one.startswith("work")]
        assert agent._promote_handle(job)
        agent.interrupt()
        await turns.settle()
        assert agent.executor.get_task(job).done() is False
        # Stopped with the turn or not: the call is answered once, as one that goes on.
        [answer] = [
            one
            for one in agent.controller.conversation.get_messages()
            if one.metadata.get("job_id") == job
        ]
        assert f"running in background as job {job}" in answer.content

        work.release.set()
        await wait_until(lambda: job not in agent.model_calls)
        await turns.settle()
        assert llm.call_count == (2 if reports else 1)


async def test_a_stopped_call_does_not_move_to_the_background(tmp_path):
    llm = ScriptedLLM([_calls(True, "work"), ScriptEntry("Fine.")])
    async with queued_turns(tmp_path, llm, tool_format="native") as turns:
        agent, work = turns.agent, _Work()
        shown = _add(agent, work)
        turns.send("go")
        await asyncio.wait_for(work.started.wait(), 10)
        [job] = agent.model_calls
        work.cleared_up.clear()
        agent.interrupt()
        # From the thread of a front end as well as from the loop.
        await asyncio.to_thread(agent._promote_handle, job)
        assert not agent._promote_handle(job)
        work.cleared_up.set()
        await turns.settle()
        await wait_until(lambda: not agent.model_calls)
        assert "task_promoted" not in shown.kinds
        [answer] = [
            one
            for one in agent.controller.conversation.get_messages()
            if one.role == "tool"
        ]
        assert "nterrupted" in answer.content


async def test_a_message_sent_as_the_wait_begins_moves_the_call_on(tmp_path):
    llm = ScriptedLLM([_calls(True, "work"), ScriptEntry("Hello.", match="hello")])
    async with queued_turns(tmp_path, llm, tool_format="native") as turns:
        agent, work = turns.agent, _Work()
        shown = _add(agent, work)
        turns.send("go")
        await asyncio.wait_for(work.started.wait(), 10)
        turns.send("hello")
        await turns.settle()
        assert "task_promoted" in shown.kinds
        assert not work.release.is_set() and agent.model_calls
        work.release.set()
        await wait_until(lambda: not agent.model_calls)
