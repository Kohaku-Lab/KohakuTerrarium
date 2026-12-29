"""Windowed resume against sessions a real agent recorded.

Every resume here is also re-run over the whole event log by the suite-wide
shadow check in ``tests/conftest.py``, which fails the test on any difference.
"""

import asyncio
import os
import random

import pytest

import kohakuterrarium.core.agent.history.compact as compact_mod
from kohakuterrarium.core.agent import Agent
from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.session.conversation.chosen import selected_branch_view
from kohakuterrarium.modules.tool.base import BaseTool, ExecutionMode, ToolResult
from kohakuterrarium.session.history.raw import TargetUserMessageLineageError
from kohakuterrarium.session.resume import images
from kohakuterrarium.session.resume.resume import inject_saved_state
from kohakuterrarium.session.readonly.live import LiveReadView
from kohakuterrarium.session.conversation.line import read_log_end
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.testing.llm import ScriptedLLM, ScriptEntry

from tests.helpers.sessions.shown_turns import assert_index_shows_the_same

NAME = "alice"
# 38 and 58: results that arrive after their calls were summarized. KT_WINDOW_SEEDS=n
# runs the first n sessions instead.
SEEDS = (3, 17, 27, 30, 35, 38, 44, 47, 56, 58)
if "KT_WINDOW_SEEDS" in os.environ:
    SEEDS = range(int(os.environ["KT_WINDOW_SEEDS"]))


class _Echo(BaseTool):
    @property
    def tool_name(self) -> str:
        return "echo"

    @property
    def description(self) -> str:
        return "echo a message back"

    @property
    def execution_mode(self) -> ExecutionMode:
        return ExecutionMode.DIRECT

    async def _execute(self, args, **kwargs) -> ToolResult:
        return ToolResult(output=f"echoed: {args.get('content', '')}")


class _Slow(_Echo):
    """A background tool whose result arrives only once the test releases it."""

    def __init__(self):
        super().__init__()
        self.release = asyncio.Event()

    @property
    def tool_name(self) -> str:
        return "slow"

    @property
    def execution_mode(self) -> ExecutionMode:
        return ExecutionMode.BACKGROUND

    async def _execute(self, args, **kwargs) -> ToolResult:
        await self.release.wait()
        return await super()._execute(args, **kwargs)


class _TurnLLM(ScriptedLLM):
    """Call a tool when the question asks for one, then answer in text."""

    def _find_entry(self, messages):
        last = messages[-1] if messages else {}
        content = last.get("content")
        asked = last.get("role") == "user" and isinstance(content, str)
        if asked and "slow question" in content:
            return ScriptEntry(response=f"[/slow]call {self.call_count}[slow/]")
        if asked and "question" in content and self.call_count % 2 == 0:
            return ScriptEntry(response=f"[/echo]call {self.call_count}[echo/]")
        return ScriptEntry(response=f"answer {self.call_count}")


@pytest.fixture(autouse=True)
def _compact_llm(monkeypatch):
    monkeypatch.setattr(
        compact_mod, "create_llm_from_profile_name", lambda _: ScriptedLLM(["summary"])
    )


async def _agent() -> Agent:
    agent = await Agent.build(
        AgentConfig(
            name=NAME,
            tool_format="bracket",
            include_tools_in_prompt=False,
            include_hints_in_prompt=False,
            compact={
                "cooldown_seconds": 0,
                "keep_recent_turns": 1,
            },
        ),
        llm=_TurnLLM(),
        io="headless",
        tools=[_Echo(), slow := _Slow()],
    )
    agent.slow_tool = slow
    return agent


def _new_store(path) -> SessionStore:
    store = SessionStore(str(path))
    store.init_meta(
        session_id="s",
        config_type="agent",
        config_path="",
        pwd=str(path.parent),
        agents=[NAME],
    )
    return store


async def _open(path, *, fresh: bool = False) -> tuple[Agent, SessionStore]:
    store = _new_store(path) if fresh else SessionStore(str(path))
    agent = await _agent()
    if not fresh:
        inject_saved_state(agent, store, NAME)
    await agent.start()
    agent.attach_session_store(store)
    return agent, store


async def _close(agent: Agent, store: SessionStore) -> None:
    await agent.stop()
    store.close()


def _busy(agent: Agent) -> bool:
    jobs = agent.executor.job_store
    return bool(jobs.get_running_jobs() or jobs.get_pending_jobs())


def _heard(message) -> tuple:
    """What the model reads of ``message``."""
    if message.role == "system":
        return ("system",)
    return message.role, message.content, message.tool_calls, message.tool_call_id


async def _settle(agent: Agent) -> None:
    """Release the background tool and let its result reach the conversation."""
    agent.slow_tool.release.set()
    for _ in range(1000):
        if not _busy(agent):
            break
        await asyncio.sleep(0.01)
    await asyncio.sleep(0.05)
    agent.slow_tool.release.clear()


def _cut_off_a_turn(path) -> None:
    """Record the opening events of a turn that never reached its snapshot."""
    store = SessionStore(str(path))
    try:
        selected = store.event_digest(NAME).select(None)
        lineage = [[t, b] for t, b in sorted(selected.items()) if t > 0 and b > 0]
        turn = max(selected, default=0) + 1
        branch = store.max_branch_id(NAME, turn) + 1
        for kind, data in (
            ("user_input", {"content": "question cut off"}),
            ("user_message", {"content": "question cut off"}),
            ("processing_start", {}),
            ("text_chunk", {"content": "half an ans", "chunk_seq": 0}),
        ):
            store.append_event(
                NAME,
                kind,
                dict(data),
                turn_index=turn,
                branch_id=branch,
                parent_branch_path=lineage,
            )
    finally:
        store.close()


async def _compact(agent: Agent) -> None:
    manager = agent.compact_manager
    manager._llm = ScriptedLLM(["a summary"])
    if manager.trigger_compact():
        await manager.wait_for_current()


async def test_resume_after_compaction_reads_only_the_unreplaced_events(tmp_path):
    path = tmp_path / "s.kohakutr"
    agent, store = await _open(path, fresh=True)
    for turn in range(12):
        await agent.run(f"question {turn}")
        if turn % 4 == 3:
            await _compact(agent)
    live = agent.controller.conversation.snapshot_messages(preserve_pending_tail=True)
    await _close(agent, store)

    store = SessionStore(str(path))
    try:
        total = len(store.get_events(NAME))
        end = read_log_end(store, NAME)
        assert end.skipped > total // 2
        assert len(end.events) < total // 2
        resumed = await _agent()
        inject_saved_state(resumed, store, NAME)
        restored = resumed.controller.conversation.snapshot_messages(
            preserve_pending_tail=True
        )
        assert [m["content"] for m in restored] == [m["content"] for m in live]
    finally:
        store.close()


async def _compacted_session(path, turns: int = 12) -> None:
    agent, store = await _open(path, fresh=True)
    for turn in range(turns):
        await agent.run(f"question {turn}")
        if turn % 4 == 3:
            await _compact(agent)
    await _close(agent, store)


def _count_whole_reads(store, monkeypatch, reads: list | None = None) -> list[str]:
    reads = [] if reads is None else reads
    whole = store.get_events

    def counted(*args, **kwargs):
        reads.append(args[0])
        return whole(*args, **kwargs)

    monkeypatch.setattr(store, "get_events", counted)
    return reads


async def test_compaction_reads_no_whole_log(tmp_path, monkeypatch):
    path = tmp_path / "s.kohakutr"
    agent, store = await _open(path, fresh=True)
    try:
        for turn in range(6):
            await agent.run(f"question {turn}")
        reads = _count_whole_reads(store, monkeypatch)
        await _compact(agent)
        assert reads == []
        await agent._session_output.drain()
        summaries = [
            e for e in store._iter_events(NAME) if e.get("type") == "compact_complete"
        ]
        assert len(summaries) == 1
        assert (
            summaries[0]["replaced_to_event_id"]
            > summaries[0]["replaced_from_event_id"]
        )
        _, row = next(store.lines.heads(NAME))
        assert row["after"] == summaries[0]["event_id"]
    finally:
        await _close(agent, store)


async def test_turn_content_and_regeneration_copy_no_event_twice(tmp_path, monkeypatch):
    path = tmp_path / "s.kohakutr"
    agent, store = await _open(path, fresh=True)
    try:
        for turn in range(4):
            await agent.run(f"question {turn}")
        await agent.regenerate_last_response()
        reads = _count_whole_reads(store, monkeypatch)
        assert agent._user_message_content_for_turn(2) == "question 1"
        assert (
            agent._user_message_content_for_turn(4, branch_view={4: 1}) == "question 3"
        )
        assert agent._user_message_content_for_turn(9) is None
        assert reads == []
        assert [e["content"] for e in store.user_message_events(NAME, 4, 2)] == [
            "question 3"
        ]
        assert store.user_message_events(NAME, 4, 7) == []
    finally:
        await _close(agent, store)


@pytest.mark.parametrize("again", ["edit", "retry"])
async def test_a_message_before_a_compaction_is_run_again_from_a_part_of_the_log(
    tmp_path, monkeypatch, again
):
    path = tmp_path / "s.kohakutr"
    await _compacted_session(path)
    agent, store = await _open(path)
    try:
        asked = store.user_message_events(NAME, 2, 1)[0]["content"]
        first = store.user_message_events(NAME, 1, 1)[0]["content"]
        reads = _count_whole_reads(store, monkeypatch)
        _count_whole_reads(LiveReadView, monkeypatch, reads)
        before = len(agent.llm.call_log)
        if again == "edit":
            asked = "asked otherwise"
            await agent.edit_and_rerun(0, asked, turn_index=2, branch_view={1: 1, 2: 1})
        else:
            await agent.regenerate_last_response(turn_index=2)
        said = [m["content"] for m in agent.llm.call_log[before] if m["role"] == "user"]
        assert [text for text in said if not text.startswith("[Tool ")] == [
            first,
            asked,
        ]
        assert reads == []
    finally:
        await _close(agent, store)


async def test_replayable_history_is_read_only_when_a_front_end_wants_it(
    tmp_path, monkeypatch
):
    path = tmp_path / "s.kohakutr"
    await _compacted_session(path)
    store = SessionStore(str(path))
    try:
        expected = store.get_resumable_events(NAME)
        reads = _count_whole_reads(store, monkeypatch)
        unread = await _agent()
        inject_saved_state(unread, store, NAME)
        # A front end that renders history from the store drops it unread.
        unread._pending_resume_events = None
        assert unread._pending_resume_events is None
        assert reads == []

        replayed = await _agent()
        inject_saved_state(replayed, store, NAME)
        assert reads == []
        assert replayed._pending_resume_events == expected
        assert replayed._pending_resume_events == expected
        assert reads == [NAME]
    finally:
        store.close()


async def test_image_check_never_keeps_the_whole_log_in_memory(tmp_path, monkeypatch):
    path, picture = tmp_path / "s.kohakutr", tmp_path / "seen.png"
    picture.write_bytes(b"there")
    await _compacted_session(path)
    agent, store = await _open(path)
    try:
        part = {"type": "image_url", "image_url": {"url": picture.as_uri()}}
        await agent.run([{"type": "text", "text": "look"}, part])
    finally:
        await _close(agent, store)
    store = SessionStore(str(path))
    try:
        reads = _count_whole_reads(store, monkeypatch)
        report, plans, read = images._inspect_store(store)
        assert (report.issues, plans, reads) == ((), [], [])
        assert read[NAME].end is not None
        assert part in read[NAME].final_messages()[-2]["content"]
        picture.unlink()
        report, plans, _ = images._inspect_store(store)
        assert [issue.image.url for issue in report.issues] == [picture.as_uri()]
        assert report.issues[0].image.repairable
        assert (len(plans), reads) == (1, [])
    finally:
        store.close()


@pytest.mark.parametrize("seed", SEEDS)
async def test_random_sessions_go_on_with_what_the_model_had(tmp_path, seed):
    rng = random.Random(seed)
    path = tmp_path / "s.kohakutr"
    agent, store = await _open(path, fresh=True)
    asked = 0
    ops = ["turn", "slow", "settle", "compact", "regen", "edit", "reopen", "cut"]
    for _ in range(rng.randint(12, 30)):
        op = rng.choices(ops, [10, 2, 2, 3, 2, 2, 3, 1])[0]
        if op == "turn" or asked == 0:
            await agent.run(f"question {asked}")
            asked += 1
        elif op == "slow":
            await agent.run(f"slow question {asked}")
            asked += 1
        elif op == "settle":
            await _settle(agent)
        elif op == "compact":
            await _compact(agent)
        elif op in ("regen", "edit") and _busy(agent):
            continue
        elif op == "regen":
            turns = [None, *agent._live_user_turns()]
            await agent.regenerate_last_response(turn_index=rng.choice(turns))
        elif op == "edit":
            turns = agent._live_user_turns()
            if turns:
                # A turn whose lineage the live view no longer selects is refused.
                try:
                    await agent.edit_and_rerun(
                        0,
                        f"question edited {asked}",
                        turn_index=rng.choice(turns),
                        branch_view=rng.choice([None, selected_branch_view(agent)]),
                    )
                except TargetUserMessageLineageError:
                    pass
        else:
            goes_on = op == "cut" or _busy(agent)
            await _close(agent, store)
            # A turn that a result began may have ended during the close.
            had = agent.controller.conversation.get_messages()
            if op == "cut":
                _cut_off_a_turn(path)
            agent, store = await _open(path)
            has = agent.controller.conversation.get_messages()
            assert goes_on or [_heard(m) for m in has] == [_heard(m) for m in had]
    await _close(agent, store)
    agent, store = await _open(path)
    await agent.run("question after the last resume")
    branches = {turn: 1 for turn in range(1, 1 + len(agent._live_user_turns()))}
    views = [None, selected_branch_view(agent), {min(branches, default=1): 1}]
    assert assert_index_shows_the_same(store, NAME, views)
    await _close(agent, store)
