"""The jobs of sub-agents: how they end, who pays, and what reaches a running one."""

import asyncio

import pytest

from kohakuterrarium.core.budget import IterationBudget
from kohakuterrarium.core.jobs.job import JobState, JobStore
from kohakuterrarium.core.registry import Registry
from kohakuterrarium.modules.plugin.manager.manager import PluginManager
from kohakuterrarium.modules.subagent.config import SubAgentConfig
from kohakuterrarium.modules.subagent.manager import SubAgentManager
from kohakuterrarium.modules.subagent.result import SubAgentResult
from kohakuterrarium.modules.tool.base import BaseTool, ToolResult
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.testing.llm import ScriptedLLM


class _EchoTool(BaseTool):
    calls = 0
    tool_name, description = "echo", "counts its calls"

    async def _execute(self, args, **kwargs):
        self.calls += 1
        return ToolResult(output="echoed")


def _manager(llm=None, **kwargs):
    llm = llm or ScriptedLLM(["done"])
    return SubAgentManager(Registry(), llm, **kwargs)


class TestRegistration:

    def test_subagents_prompt_lists_only_visible_names(self):
        mgr = _manager()
        mgr.register(SubAgentConfig(name="explore", description="finds"))
        mgr.register(SubAgentConfig(name="critic", description="critiques"))
        prompt = mgr.get_subagents_prompt(lambda name: name == "critic")
        assert "- critic: critiques" in prompt and "explore" not in prompt
        assert mgr.get_subagents_prompt(lambda name: False) == ""


class TestSpawn:
    async def test_spawn_unregistered_raises(self):
        mgr = _manager()
        with pytest.raises(ValueError, match="not registered"):
            await mgr.spawn("ghost", "task")

    async def test_post_hook_updates_persisted_canonical_metadata(self, tmp_path):
        class _Plugins(PluginManager):
            async def run_pre_hooks(self, hook, result, **kwargs):
                assert hook == "post_subagent_run"
                return SubAgentResult(
                    output="rewritten failure",
                    success=False,
                    error="rejected",
                    turns=result.turns,
                )

        store = SessionStore(str(tmp_path / "hook-result.kohakutr"))
        store.init_meta("hook", "agent", str(tmp_path), str(tmp_path), ["parent"])
        mgr = _manager(ScriptedLLM(["original success"]))
        mgr._session_store = store
        mgr._parent_name = "parent"
        mgr._parent_plugins = _Plugins()
        mgr.register(SubAgentConfig(name="explore", max_turns=1))
        try:
            job_id = await mgr.spawn("explore", "task", background=False)
            result = mgr.get_result(job_id)
            meta = store.find_subagent_run(job_id, parent="parent")["meta"]
            assert result.success is False
            assert meta["success"] is False
            assert meta["error"] == "rejected"
        finally:
            store.close()


class TestChildModelResolution:
    @pytest.mark.parametrize(
        "model,expected", [("raw-explicit", "raw-explicit"), ("inherit", "raw-local")]
    )
    async def test_spawn_resolves_child_model(self, model, expected):
        seen = []

        class Parent(ScriptedLLM):
            def with_model(self, name):
                seen.append(name)
                return ScriptedLLM(["child"])

        mgr = _manager(Parent(["parent"]), subagent_models={"chat": "raw-local"})
        mgr.register(SubAgentConfig(name="chat", max_turns=1, model=model))
        job_id = await mgr.spawn("chat", "task", background=False)
        assert mgr.get_result(job_id).output == "child"
        assert seen == [expected]


class TestRunSubagentOutcomes:

    async def test_run_subagent_exception_handler_records_error(self):
        # job.run() itself raising (not the LLM, but the job wrapper) is
        # caught by _run_subagent's generic handler → failed result +
        # ERROR job status.
        from kohakuterrarium.core.jobs.job import JobStatus, JobType
        from kohakuterrarium.modules.subagent.result import SubAgentJob

        mgr = _manager(ScriptedLLM(["x"]))
        mgr.register(SubAgentConfig(name="explore", max_turns=1))

        class _BoomJob(SubAgentJob):
            async def run(self, task):
                raise RuntimeError("job wrapper exploded")

        # Spawn a normal one first to get a real SubAgent instance.
        normal_id = await mgr.spawn("explore", "t", background=False)
        normal_job = mgr._jobs[normal_id]
        job_id = "manual-job"
        # Register the job status so the handler's update_status lands.
        mgr.job_store.register(
            JobStatus(job_id=job_id, job_type=JobType.SUBAGENT, type_name="explore")
        )
        boom = _BoomJob(normal_job.subagent, job_id)
        result = await mgr._run_subagent(job_id, boom, "task")
        assert result.success is False
        assert "job wrapper exploded" in result.error
        assert mgr.get_status(job_id).state is JobState.ERROR

    async def test_interrupted_subagent_result_marks_job_cancelled(self):
        # A sub-agent that returns an interrupted SubAgentResult (not a
        # raised CancelledError) → _run_subagent records CANCELLED.
        class _SelfInterruptLLM:
            model = "x"

            def __init__(self):
                self._sa_holder = []

            async def chat(self, messages, *, stream=True, **kwargs):
                yield "partial "
                # Cancel the sub-agent mid-stream so run() returns an
                # interrupted result rather than raising.
                if self._sa_holder:
                    self._sa_holder[0].cancel()
                yield "more"

        llm = _SelfInterruptLLM()
        mgr = SubAgentManager(Registry(), llm)
        mgr.register(SubAgentConfig(name="explore", max_turns=3))
        job_id = await mgr.spawn("explore", "task", background=True)
        # Wire the sub-agent into the LLM so it can self-cancel.
        llm._sa_holder.append(mgr._jobs[job_id].subagent)
        result = await mgr.wait_for(job_id)
        assert result.interrupted is True
        assert mgr.get_status(job_id).state is JobState.CANCELLED

    async def test_result_metadata_records_actual_model_identity(self):
        llm = ScriptedLLM(["done"])
        llm.model = "gpt-worker"
        llm._llm_identifier = "openai/worker@reasoning=high"
        mgr = SubAgentManager(Registry(), llm)
        mgr.register(SubAgentConfig(name="explore", model="parent"))

        job_id = await mgr.spawn("explore", "task", background=False)
        result = mgr.get_result(job_id)

        assert result.metadata["subagent"] == "explore"
        assert result.metadata["llm_name"] == "openai/worker@reasoning=high"
        assert result.metadata["model"] == "gpt-worker"


class _WaitingLLM(ScriptedLLM):
    """Its first answer comes when the test lets it."""

    def __init__(self, answers=("late",)):
        super().__init__(list(answers))
        self.asked, self.release = asyncio.Event(), asyncio.Event()

    async def chat(self, messages, **kwargs):
        self.asked.set()
        await self.release.wait()
        async for chunk in super().chat(messages, **kwargs):
            yield chunk


def _explorer(llm, **config):
    manager = _manager(llm)
    manager.register(SubAgentConfig(name="explore", **{"max_turns": 5, **config}))
    return manager


class TestJobs:
    async def test_a_finished_run_leaves_its_result_and_its_conversation(self):
        manager = _explorer(ScriptedLLM(["the answer"]))
        job_id = await manager.spawn("explore", "find the bug", background=False)
        assert manager.get_result(job_id).output == "the answer"
        assert manager.get_status(job_id).state is JobState.DONE
        assert manager.get_running_jobs() == []
        spoken = str(manager.get_subagent_conversation(job_id))
        assert "find the bug" in spoken and "the answer" in spoken

    async def test_runs_the_job_store_forgot_are_let_go(self):
        """Each holds its whole conversation, for as long as the creature lives."""
        manager = _explorer(ScriptedLLM(["x"]))
        manager.job_store = JobStore(max_completed=2)
        ids = [
            await manager.spawn("explore", "task", background=False) for _ in range(5)
        ]
        known = [manager.get_subagent_conversation(one) is not None for one in ids]
        assert known == [False, False, True, True, True]
        assert [manager.get_result(one) is not None for one in ids] == known
        assert set(await manager.wait_all()) == set(ids[2:])

    async def test_a_run_that_fails_is_an_error(self):
        class Boom(ScriptedLLM):
            async def chat(self, messages, **kwargs):
                raise RuntimeError("provider down")
                yield

        manager = _explorer(Boom([]))
        job_id = await manager.spawn("explore", "task", background=False)
        assert manager.get_result(job_id).success is False
        assert manager.get_status(job_id).state is JobState.ERROR

    async def test_what_is_unknown_is_none_and_no_error(self):
        manager = _manager()
        assert await manager.wait_for("ghost") is None
        assert await manager.cancel("ghost") is False
        assert await manager.cancel_all() == 0 and await manager.wait_all() == {}
        assert manager.get_subagent_conversation("ghost") is None
        assert await manager.send_to_subagent("hi", job_id="ghost") is False
        assert await manager.send_to_subagent("hi", name="ghost") is False

    @pytest.mark.parametrize("how", ["one", "all", "request", "wait", "wait_all"])
    async def test_a_running_job_is_cancelled(self, how):
        llm = _WaitingLLM()
        manager = _explorer(llm)
        job_id = await manager.spawn("explore", "task", background=True)
        await llm.asked.wait()
        task = manager.get_task(job_id)
        if how == "one":
            assert await manager.cancel(job_id) is True
        elif how == "all":
            assert await manager.cancel_all() == 1
        elif how == "request":
            assert manager.request_cancel_all(skip={job_id}) == {}
            assert manager.request_cancel_all() == {job_id: task} and not task.done()
            assert manager.request_cancel_all() == {job_id: task}
        elif how == "wait":
            result = await manager.wait_for(job_id, timeout=0.01)
            assert (result.success, result.cancelled) == (False, True)
        else:
            assert job_id in await manager.wait_all(timeout=0.01)
            await manager.cancel(job_id)
        await asyncio.gather(task, return_exceptions=True)
        assert manager.get_status(job_id).state is JobState.CANCELLED
        assert manager.request_cancel_all() == {}


@pytest.mark.parametrize("by", ["job_id", "name"])
async def test_a_message_reaches_a_running_sub_agent_only(by):
    llm = _WaitingLLM(["initial answer", "reply to the user"])
    manager = _explorer(llm)
    job_id = await manager.spawn("explore", "do the task", background=True)
    await llm.asked.wait()
    target = {by: job_id if by == "job_id" else "explore"}
    assert await manager.send_to_subagent("also the follow-up", **target) is True
    llm.release.set()
    result = await manager.wait_for(job_id)
    assert result.success is True and "reply to the user" in result.output
    assert "also the follow-up" in str(llm.call_log[1])
    assert await manager.send_to_subagent("too late", **target) is False


@pytest.mark.parametrize(
    "config, spent_by_the_parent, turns",
    [
        ({"budget_allocation": 1}, 0, 1),
        ({"budget_inherit": True}, 2, 2),
        ({"budget_inherit": False}, 0, 4),
    ],
)
async def test_whose_budget_a_sub_agent_uses(config, spent_by_the_parent, turns):
    tool = _EchoTool()
    registry = Registry()
    registry.register_tool(tool)
    llm = ScriptedLLM(["[/echo]\n[echo/]"] * 9)
    manager = SubAgentManager(registry, llm, tool_format="bracket")
    manager.iteration_budget = IterationBudget(remaining=2, total=2)
    manager.register(SubAgentConfig(name="x", tools=["echo"], max_turns=4, **config))
    await manager.spawn("x", "loop", background=False)
    assert 2 - manager.iteration_budget.remaining == spent_by_the_parent
    assert tool.calls == turns
