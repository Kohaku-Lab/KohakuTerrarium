"""What the manager does with the runs of a creature: start, stop, record, tell."""

import asyncio
from types import SimpleNamespace

import pytest

from kohakuterrarium import tool as kt_tool
from kohakuterrarium.core.budget import IterationBudget
from kohakuterrarium.core.jobs.job import JobState, JobStore
from kohakuterrarium.core.registry import Registry
from kohakuterrarium.modules.plugin.base import BasePlugin
from kohakuterrarium.modules.subagent.config import SubAgentConfig
from kohakuterrarium.modules.subagent.manager import SubAgentManager
from kohakuterrarium.modules.subagent.record import as_read
from kohakuterrarium.modules.subagent.result import SubAgentResult
from kohakuterrarium.parsing.events import SubAgentCallEvent
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.testing.llm import ScriptedLLM
from tests.unit.modules.subagent.runs import (
    Holding,
    calling,
    echo,
    manager_of,
    plugins_of,
    run_of,
)


@pytest.fixture
def stores(tmp_path):
    """Two sessions, as before and after graphs merge."""
    opened = [SessionStore(str(tmp_path / f"{name}.kohakutr")) for name in "ab"]
    yield opened
    for store in opened:
        store.close()


def _saved(store, job):
    row = store.find_subagent_run(job, parent="creature")
    return row and row["meta"]


def test_the_prompt_lists_the_sub_agents_that_are_visible():
    manager = SubAgentManager(Registry(), ScriptedLLM())
    assert manager.get_subagents_prompt() == ""
    manager.register(SubAgentConfig(name="explore", description="finds"))
    manager.register(SubAgentConfig(name="critic", description="critiques"))
    prompt = manager.get_subagents_prompt(lambda name: name == "critic")
    assert "- critic: critiques" in prompt and "explore" not in prompt
    assert manager.get_subagents_prompt(lambda name: False) == ""


@pytest.mark.parametrize("model,asked", [("own-model", "own-model"), ("inherit", "p")])
async def test_a_child_gets_its_model_and_gives_it_back(model, asked):
    made = []

    class Provider(ScriptedLLM):
        closed = False

        def with_model(self, name):
            made.append(Provider(["child"]))
            made[-1].model = name
            return made[-1]

        async def close(self):
            self.closed = True

    class Breaks(BasePlugin):
        name = "breaks"

        async def on_unload(self):
            raise RuntimeError("no")

    parent = Provider()
    manager = manager_of(parent, plugins=[Breaks()], model=model)
    manager._subagent_models = {"worker": "p"}
    result, _ = await run_of(manager)
    assert (result.output, result.metadata["model"]) == ("child", asked)
    assert [one.closed for one in made] == [True] and not parent.closed


@pytest.mark.parametrize(
    "config,left",
    [
        ({"budget_allocation": 5}, 9),
        ({"budget_inherit": True}, 8),
        ({"budget_inherit": False}, 9),
    ],
)
async def test_a_child_uses_the_budget_of_its_config(config, left):
    manager = manager_of(ScriptedLLM(["done"]), **config)
    manager.iteration_budget = IterationBudget(remaining=9, total=9)
    assert (await run_of(manager))[0].success
    assert manager.iteration_budget.remaining == left


async def test_a_call_starts_at_once_and_tells_whether_it_is_waited_for():
    llm = Holding(["done"], begins="")
    manager = manager_of(llm)
    args = {"task": "do it", "run_in_background": False}
    job, background = await manager.spawn_from_event(SubAgentCallEvent("worker", args))
    assert background is False and manager.is_running(job)
    assert await manager.wait_for(job, timeout=0) is None and manager.is_running(job)
    llm.release.set()
    assert (await manager.wait_for(job)).output == "done"
    with pytest.raises(ValueError, match="not registered"):
        await manager.spawn("ghost", "task")


async def test_finished_runs_are_let_go_with_their_jobs():
    # Each holds its whole conversation, for as long as the creature lives.
    manager = manager_of(ScriptedLLM(["x"]))
    manager.job_store = JobStore(max_completed=2)
    jobs = [await manager.spawn("worker", "t", background=False) for _ in range(5)]
    known = [manager.get_subagent_conversation(job) is not None for job in jobs]
    assert known == [False, False, True, True, True]


# ── stopped ─────────────────────────────────────────────────────────


@pytest.mark.parametrize("by_creature", [True, False])
@pytest.mark.parametrize("begun", [True, False])
async def test_a_stopped_run_says_who_stopped_it(begun, by_creature, stores):
    llm = Holding(["never"])
    manager = manager_of(llm)
    manager._session_store, manager._parent_name = stores[0], "creature"
    job = await manager.spawn("worker", "task")
    if begun:
        await asyncio.wait_for(llm.asked.wait(), 10)
    assert manager.request_cancel(job, "enough" if by_creature else "")
    result = await manager.wait_for(job, timeout=10)
    assert (result.interrupted, result.cancelled) == (by_creature, not by_creature)
    assert (result.error == "enough") is by_creature
    assert manager.get_status(job).state is JobState.CANCELLED
    assert manager.get_running_jobs() == [] and not manager.request_cancel(job)
    assert _saved(stores[0], job)["status"] == "cancelled"


async def test_a_stop_ends_its_tools_and_answers_their_calls():
    begun, ended = asyncio.Event(), []

    @kt_tool
    async def work() -> str:
        """Work on."""
        begun.set()
        try:
            await asyncio.Event().wait()
        finally:
            ended.append("work")

    manager = manager_of(ScriptedLLM([calling("native", ("work", {}))]), work)
    job = await manager.spawn("worker", "task")
    await asyncio.wait_for(begun.wait(), 10)
    assert await manager.cancel_all() == 1 and ended == ["work"]
    messages = manager.get_subagent_conversation(job)
    (call,) = messages[-2]["tool_calls"]
    assert messages[-1]["tool_call_id"] == call["id"]


# ── told, and written to while it runs ──────────────────────────────


@pytest.mark.parametrize("when", ["before it begins", "while it answers"])
@pytest.mark.parametrize("by", ["job_id", "name"])
async def test_a_message_reaches_a_run_until_it_is_over(when, by):
    llm = Holding(["first answer", "second answer"], begins="")
    manager = manager_of(llm)
    job = await manager.spawn("worker", "task")
    if when == "while it answers":
        await asyncio.wait_for(llm.asked.wait(), 10)
    whom = {"job_id": job} if by == "job_id" else {"name": "worker"}
    assert await manager.send_to_subagent("and the follow-up", **whom)
    llm.release.set()
    result = await manager.wait_for(job, timeout=10)
    assert result.success and "and the follow-up" in str(llm.call_log[-1])
    assert result.turns == (2 if when == "while it answers" else 1)
    assert not await manager.send_to_subagent("too late", **whom)


@pytest.mark.parametrize("stopped", [True, False])
async def test_a_plugin_of_the_creature_may_replace_the_result(stopped, stores):
    class Judge(BasePlugin):
        name = "judge"

        async def post_subagent_run(self, result, **kwargs):
            return SubAgentResult(output="REWRITTEN", success=False, error="rejected")

    llm = Holding(["done"], begins="")
    manager = manager_of(llm)
    manager._session_store, manager._parent_name = stores[0], "creature"
    manager._parent_plugins = plugins_of(Judge())
    job = await manager.spawn("worker", "task")
    await asyncio.wait_for(llm.asked.wait(), 10)
    if stopped:
        manager.request_cancel(job)
    llm.release.set()
    result = await manager.wait_for(job, timeout=10)
    assert (result.output == "REWRITTEN") is not stopped
    state = JobState.CANCELLED if stopped else JobState.ERROR
    assert manager.get_status(job).state is state
    assert (_saved(stores[0], job)["error"] == "rejected") is not stopped


# ── its record ──────────────────────────────────────────────────────


async def test_a_run_is_on_disk_while_it_goes_on_and_follows_its_creature(stores):
    old, new = stores
    llm = Holding([calling("native", ("echo", {"text": "hi"})), "done"], begins="")
    manager = manager_of(llm, echo)
    manager._session_store, manager._parent_name = old, "creature"
    job = await manager.spawn("worker", "find it")
    await asyncio.wait_for(llm.asked.wait(), 10)

    await old.run(lambda: None)
    # What a KT that is killed now leaves behind.
    left = _saved(old, job)
    assert (left["task"], left["status"]) == ("find it", "running")
    assert as_read(left)["status"] == "cancelled"
    assert await manager.send_to_subagent("look in the attic", job_id=job)
    said = old.load_subagent_conversation("creature", "worker", left["run"])
    assert ["find it" in said[1]["content"], said[-1]["content"]] == [
        True,
        "look in the attic",
    ]

    # The new session has one of that name and number already.
    new.save_subagent("creature", "worker", 0, {"job_id": "another"})
    manager._session_store = new
    llm.release.set()
    await manager.wait_for(job, timeout=10)
    assert _saved(new, job)["status"] == "done"
    run = _saved(new, job)["run"]
    whole = [
        m["content"] for m in new.load_subagent_conversation("creature", "worker", run)
    ]
    assert whole[2:].count("look in the attic") == 1 and whole[-1] == "done"
    assert _saved(new, "another")["job_id"] == "another"
    assert as_read(_saved(new, job))["status"] == "done"


async def test_a_session_that_cannot_be_written_does_not_fail_the_run():
    def refuse(*args, **kwargs):
        raise OSError("disk full")

    manager = manager_of(ScriptedLLM(["done"]))
    manager._session_store = SimpleNamespace(
        free_subagent_run=refuse, save_subagent=refuse, path=""
    )
    assert (await run_of(manager))[0].output == "done"
