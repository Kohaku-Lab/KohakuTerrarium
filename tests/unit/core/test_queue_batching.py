"""Behavioral tests for the queue-first batching guarantees.

Written against the PUBLIC surface only (``inject_event`` / ``run`` /
``pause`` / activity observation) — no queue internals — so they encode
the observable contract the redesign targets: simultaneous events batch
into ONE turn with ONE combined delivery banner, instead of each waking
its own serial turn with its own banner.
"""

import asyncio

import pytest

from kohakuterrarium.bootstrap import llm as bootstrap_llm
from kohakuterrarium.core.agent import Agent
from kohakuterrarium.core.config.types import AgentConfig, InputConfig, OutputConfig
from kohakuterrarium.core.events import (
    create_tool_complete_event,
)
from kohakuterrarium.modules.tool.base import BaseTool, ExecutionMode, ToolResult
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.testing.llm import ScriptedLLM
from kohakuterrarium.testing.output import OutputRecorder
from tests.helpers.waiting import wait_until


@pytest.fixture
def patched_llm(monkeypatch):
    class _Patch:
        def __init__(self):
            self.script: list = ["OK"]

        def set_script(self, script):
            self.script = script

    p = _Patch()

    def _fake_create(config, llm=None):
        return ScriptedLLM(p.script)

    monkeypatch.setattr(bootstrap_llm, "create_llm_provider", _fake_create)
    from kohakuterrarium.bootstrap import agent_init

    monkeypatch.setattr(agent_init, "create_llm_provider", _fake_create)
    return p


@pytest.fixture
def make_agent(patched_llm, tmp_path):
    def _build(*, script=None):
        if script is not None:
            patched_llm.set_script(script)
        cfg = AgentConfig(
            name="q_agent",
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
        agent = Agent(cfg)
        agent.output_router.default_output = OutputRecorder()
        return agent

    return _build


def _spy_activities(agent) -> list[tuple]:
    captured: list[tuple] = []
    original = agent.output_router.notify_activity

    def spy(activity_type, detail, metadata=None, **kwargs):
        captured.append((activity_type, dict(metadata or {})))
        return original(activity_type, detail, metadata=metadata, **kwargs)

    agent.output_router.notify_activity = spy  # type: ignore[assignment]
    return captured


def _put_after_hops(agent, event, hops: int) -> None:
    """Fire ``agent.inject_event(event)`` after ``hops`` scheduling hops.

    Mimics a completion that reaches the inbox across several
    create_task / done-callback hops: a background TOOL completion lands
    in ~1 hop, a backgroundified SUB-AGENT completion in ~3 (its handle's
    done-callback create_tasks a wrapper that create_tasks the delivery)."""
    if hops <= 0:
        asyncio.ensure_future(agent.inject_event(event))
        return
    asyncio.get_running_loop().call_soon(_put_after_hops, agent, event, hops - 1)


class TestBatchingInvariants:
    async def test_multi_hop_completion_batches_with_direct_one(self, make_agent):
        # A bg TOOL completion reaches the inbox in ~1 hop; a
        # backgroundified SUB-AGENT completion in ~3. A simultaneous MIX
        # must still batch into ONE turn — the settle window spans the hop
        # gap. Regression guard for a single ``sleep(0)``, which coalesces
        # only the shallow path and would slip the sub-agent to turn 2.
        agent = make_agent(script=["batched across hops"])
        await agent.start()
        try:
            captured = _spy_activities(agent)
            # Both fire in the same tick: one lands immediately, one after a
            # done-callback + create_task chain (2 hops behind).
            _put_after_hops(
                agent, create_tool_complete_event(job_id="bash_fast", content="f"), 0
            )
            _put_after_hops(
                agent, create_tool_complete_event(job_id="agent_slow", content="s"), 2
            )
            await wait_until(lambda: agent.llm.call_count and not agent.is_processing)
            banners = [m for k, m in captured if k == "background_result"]
            assert len(banners) == 1, (
                "a 1-hop and a multi-hop completion firing together must "
                f"batch into ONE delivery banner, got {len(banners)}"
            )
            assert {j["job_id"] for j in banners[0]["jobs"]} == {
                "bash_fast",
                "agent_slow",
            }
            assert agent.llm.call_count == 1
        finally:
            await agent.stop()

    async def test_what_came_in_a_pause_is_one_turn_and_a_message_among_it_opens_it(
        self, make_agent, tmp_path
    ):
        # A user's message behind a background completion of the SAME batch must
        # still advance the turn, so that its session record carries the new
        # (turn_index, branch_id) and not those of the turn before.
        store = SessionStore(str(tmp_path / "s.kohakutr"))
        store.init_meta(
            session_id="s1",
            config_type="agent",
            config_path="x",
            pwd=str(tmp_path),
            agents=["q_agent"],
        )
        agent = make_agent()
        agent.attach_session_store(store)
        await agent.start()
        frames = _spy_activities(agent)
        try:
            agent.pause()
            for job in ("bash_1", "bash_2"):
                done = create_tool_complete_event(job_id=job, content="done")
                assert await agent.inject_event(done) is False
            assert not await agent.inject_input(
                "hi there", source="web", pending_id="c_folded"
            )
            agent.resume()
            await wait_until(lambda: agent.llm.call_count and not agent.is_processing)
            assert agent.llm.call_count == 1
            assert agent.waiting_events == []
            # The message opens the turn: it is recorded as the turn's
            # user_input pair (the branch tree's turn record), not as injected.
            records = [
                (e["type"], e.get("pending_id"), e["turn_index"], e["branch_id"])
                for e in store.get_events("q_agent")
                if e["type"] in ("user_input", "user_message", "user_input_injected")
            ]
            assert records == [
                ("user_input", "c_folded", 1, 1),
                ("user_message", "c_folded", 1, 1),
            ]
            injected_frames = [f for f in frames if f[0] == "user_input_injected"]
            assert len(injected_frames) == 1
            assert injected_frames[0][1]["pending_id"] == "c_folded"
            assert injected_frames[0][1]["turn_index"] == 1
        finally:
            await agent.stop()
            store.close()

    async def test_mixed_busy_batch_one_banner_and_queue_drains(self, make_agent):
        # Results of a tool and a sub-agent, and a message, arriving DURING a
        # turn fold into it: one combined delivery banner for the two
        # completions, and all three reach the conversation in the turn.
        started = asyncio.Event()
        release = asyncio.Event()

        class _SlowTool(BaseTool):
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
                started.set()
                await release.wait()
                return ToolResult(output="slow done")

        agent = make_agent(script=["[/slow]x=1[slow/]", "wrapped up"])
        agent.registry.register_tool(_SlowTool())
        agent.executor.register_tool(_SlowTool())
        await agent.start()
        try:
            captured = _spy_activities(agent)
            turn = asyncio.create_task(agent.inject_input("start", source="web"))
            await asyncio.wait_for(started.wait(), timeout=30)
            # All three fold into the running turn.
            await agent.inject_event(
                create_tool_complete_event(job_id="grep_1", content="hits")
            )
            await agent.inject_event(
                create_tool_complete_event(job_id="agent_2", content="sub")
            )
            await agent.inject_input("also this", source="web")
            release.set()
            await asyncio.wait_for(turn, timeout=10)

            banners = [m for k, m in captured if k == "background_result"]
            assert (
                len(banners) == 1
            ), "the two folded completions must share ONE combined banner"
            assert {j["job_id"] for j in banners[0]["jobs"]} == {"grep_1", "agent_2"}
            assert agent.waiting_events == []
            all_user = "\n".join(
                str(m.content)
                for m in agent.controller.conversation.get_messages()
                if getattr(m, "role", None) == "user"
            )
            assert "also this" in all_user
            assert "grep_1" in all_user and "agent_2" in all_user
        finally:
            release.set()
            await agent.stop()


if __name__ == "__main__":  # pragma: no cover
    pytest.main([__file__, "-v"])
