"""Context forks and user-only side conversation lifecycle."""

import asyncio
from contextlib import closing

import pytest

from kohakuterrarium import Agent
from kohakuterrarium.builtins.user_commands.btw import BtwCommand
from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.modules.tool.base import BaseTool, ToolResult
from kohakuterrarium.modules.user_command.base import UserCommandContext
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.testing.llm import ScriptedLLM, ScriptEntry
from tests.helpers.waiting import wait_until


class BlockingParentLLM(ScriptedLLM):
    def __init__(self):
        super().__init__(["Parent complete."])
        self.entered = asyncio.Event()
        self.release = asyncio.Event()

    def fork(self):
        return ForkingLLM(["Side complete."])

    async def chat(self, messages, **kwargs):
        self.entered.set()
        await self.release.wait()
        async for chunk in super().chat(messages, **kwargs):
            yield chunk


async def test_btw_finishes_while_parent_remains_busy(tmp_path):
    provider = BlockingParentLLM()
    agent = await Agent.build(
        AgentConfig(name="parent"), llm=provider, io="headless", pwd=tmp_path
    )
    await agent.start()
    task = asyncio.create_task(agent.run("Parent task", timeout=30))
    try:
        await provider.entered.wait()
        before = agent.capture_context().messages
        command = await BtwCommand().execute(
            "Side question", UserCommandContext(agent=agent)
        )
        assert command.success
        result = await agent.subagent_manager.wait_for(command.data["job_id"])
        assert result.output == "Side complete."
        assert not task.done()
        assert agent.capture_context().messages == before
        provider.release.set()
        assert (await task).text == "Parent complete."
    finally:
        provider.release.set()
        await task
        await agent.stop()


class ForkingLLM(ScriptedLLM):
    def fork(self):
        return ForkingLLM(
            [
                ScriptEntry(
                    "Side answer.",
                    usage={
                        "total_tokens": 5,
                        "prompt_tokens": 3,
                        "completion_tokens": 2,
                    },
                )
            ]
        )


async def test_default_fork_captures_context_and_btw_does_not_mutate_parent(tmp_path):
    agent = await Agent.build(
        AgentConfig(name="parent"),
        llm=ForkingLLM(["Parent answer."]),
        io="headless",
        pwd=tmp_path,
    )
    try:
        assert "fork" in agent.registry.list_subagents()
        agent.controller.conversation.append("user", "Remember the blue bicycle.")
        before = agent.capture_context().messages
        result = await BtwCommand().execute(
            "What bicycle?", UserCommandContext(agent=agent)
        )
        assert result.success
        assert result.data["title"] == "What bicycle?"
        assert result.data["status"] == "running"
        job_id = result.data["job_id"]
        child_result = await agent.subagent_manager.wait_for(job_id)
        assert child_result.output == "Side answer."
        assert agent.capture_context().messages == before
        child = agent.subagent_manager.get_live_subagent(job_id)
        assert child.llm is not agent.llm
        assert "blue bicycle" in str(child.conversation.to_messages())
        assert child.audience == "user"
        assert child.iteration_budget is None
        assert agent.executor.job_store.get_result(job_id) is None
        assert agent.executor.job_store.get_status(job_id).preview == ""
        opened = await BtwCommand().execute("--open", UserCommandContext(agent=agent))
        listed = await BtwCommand().execute("", UserCommandContext(agent=agent))
        assert job_id in listed.output and "What bicycle?" in listed.output
        assert "Side answer." in opened.output
        assert "blue bicycle" not in opened.output
        assert "Private context fork instructions" not in opened.output
        follow = await BtwCommand().execute(
            f"--continue {job_id} What color?", UserCommandContext(agent=agent)
        )
        assert follow.success
        await agent.subagent_manager.wait_for(job_id)
        conversation, meta = agent.subagent_manager.side_conversation(job_id)
        assert "What bicycle?" in str(conversation.to_messages())
        assert "What color?" in str(conversation.to_messages())
        assert agent.capture_context().messages == before
        assert meta["inherited_message_count"] == len(before)
        assert meta["title"] == "What bicycle?"
        assert meta["status"] == "done"
        assert meta["side_turn"] == 2
        # A newer one is what the commands mean from now on; an ID names the older.
        newer = await agent.subagent_manager.start_side("Which wheel?")
        await agent.subagent_manager.wait_for(newer)
        for args, title in (("", "Which wheel?"), (f" {job_id}", "What bicycle?")):
            opened = await BtwCommand().execute(
                f"--open{args}", UserCommandContext(agent=agent)
            )
            assert opened.data["title"] == title
    finally:
        await agent.stop()


async def test_opt_out_and_nonforking_provider_fail_cleanly(tmp_path):
    for enabled in (False, True):
        agent = await Agent.build(
            AgentConfig(name="parent", fork_enabled=enabled),
            llm=ScriptedLLM(["unused"]),
            io="headless",
            pwd=tmp_path,
        )
        try:
            assert ("fork" in agent.registry.list_subagents()) is enabled
            result = await BtwCommand().execute(
                "question", UserCommandContext(agent=agent)
            )
            assert not result.success
            assert ("isolated" if enabled else "disabled") in result.error
            assert agent.llm.call_count == 0
        finally:
            await agent.stop()


async def test_side_saved_context_can_continue_after_new_parent_instance(tmp_path):
    with closing(SessionStore(str(tmp_path / "side.kohakutr"))) as store:
        agent = await Agent.build(
            AgentConfig(name="parent"), llm=ForkingLLM(), io="headless", pwd=tmp_path
        )
        agent.attach_session_store(store)
        try:
            job_id = await agent.subagent_manager.start_side("first question")
            await agent.subagent_manager.wait_for(job_id)
            row = store.find_subagent_run(job_id, parent="parent")
            assert row["meta"]["task"] == "first question"
            assert row["meta"]["audience"] == "user"
            assert row["meta"]["title"] == "first question"
            store.save_subagent(
                parent="parent",
                name="fork",
                run=row["run"],
                meta={
                    **row["meta"],
                    "title": "A meaningful summary",
                    "title_source": "llm",
                },
            )
            # As another process finds it, where nothing knows of the first run.
            agent.subagent_manager._jobs.clear()
            await agent.subagent_manager.continue_side(job_id, "follow-up")
            await agent.subagent_manager.wait_for(job_id)
            conversation, meta = agent.subagent_manager.side_conversation(job_id)
            assert "first question" in str(conversation.to_messages())
            assert "follow-up" in str(conversation.to_messages())
            assert meta["run"] == row["run"]
            assert meta["title"] == "A meaningful summary"
            assert meta["total_tokens"] == 10
            assert (
                store.find_subagent_run(job_id, parent="parent")["meta"]["total_tokens"]
                == 10
            )
        finally:
            await agent.stop()


class _Oven(BaseTool):
    tool_name = "bake"
    description = "Bake a cake."
    supports_background = True

    def __init__(self):
        super().__init__()
        self.done = asyncio.Event()

    async def _execute(self, args, **kwargs):
        await self.done.wait()
        return ToolResult(output="The cake is ready.")


class _SlowSide(ScriptedLLM):
    """A side model that answers when it is told to."""

    def __init__(self):
        super().__init__(["Green."])
        self.answers = asyncio.Event()

    async def chat(self, messages, **kwargs):
        chunks = super().chat(messages, **kwargs)
        first = await anext(chunks)
        await self.answers.wait()
        yield first
        async for chunk in chunks:
            yield chunk


class _Baker(ScriptedLLM):
    def fork(self):
        self.sides.append(_SlowSide())
        return self.sides[-1]

    @property
    def side(self):
        """The one that was asked something."""
        return next((one for one in self.sides if one.call_log), None)


def _calls_without_result(messages):
    """The calls that no tool message right behind them answers."""
    missing = set()
    for at, message in enumerate(messages):
        missing |= {call["id"] for call in message.get("tool_calls") or ()}
        for following in messages[at + 1 :]:
            if following["role"] != "tool":
                break
            missing.discard(following["tool_call_id"])
    return missing


@pytest.mark.parametrize("by", ["the user", "the model"])
async def test_a_fork_beside_a_running_job_reads_all_that_was_said(tmp_path, by):
    look = [ScriptEntry("I look.", calls=[("fork", {"task": "Which colour?"})])]
    llm = _Baker(
        [
            ScriptEntry("Baking.", calls=[("bake", {"run_in_background": True})]),
            "Noted.",
            *(look if by == "the model" else []),
            "All done.",
        ]
    )
    llm.sides = []
    oven = _Oven()
    agent = await Agent.build(
        AgentConfig(name="parent", tool_format="native"),
        llm=llm,
        tools=[oven],
        io="headless",
        pwd=tmp_path,
    )
    await agent.start()
    try:
        await agent.run("Bake a cake.", timeout=20)
        await agent.run("My bicycle is green.", timeout=20)
        asking = None
        if by == "the user":
            context = UserCommandContext(agent=agent)
            started = await BtwCommand().execute("Which colour?", context)
            assert started.success, started.error
        else:
            asking = asyncio.create_task(agent.run("Look it up.", timeout=20))
        await wait_until(lambda: llm.side is not None, what="the fork to ask")

        read = llm.side.call_log[0]
        said = [m["content"] for m in read if m["role"] in ("user", "assistant")]
        assert said[:4] == ["Bake a cake.", "Baking.", "My bicycle is green.", "Noted."]
        [told] = [m["content"] for m in read if m["role"] == "tool"]
        assert "running in background" in told
        assert not _calls_without_result(read)

        # The end of the job is for the parent alone.
        oven.done.set()
        parent = agent.controller.conversation
        if by == "the user":
            await wait_until(lambda: "cake is ready" in str(parent.to_messages()))
        (job_id,) = agent.subagent_manager._jobs
        llm.side.answers.set()
        await agent.subagent_manager.wait_for(job_id)
        if asking is not None:
            await asking
            await wait_until(lambda: "cake is ready" in str(parent.to_messages()))
        fork = agent.subagent_manager.get_live_subagent(job_id)
        assert "cake is ready" not in str(fork.conversation.to_messages())
    finally:
        await agent.stop()
