"""Unit tests for :mod:`kohakuterrarium.terrarium.session.handoff`.

A real engine moves a creature between stores while its turn, its compaction
or an attached agent is still at work.
"""

import asyncio
from types import SimpleNamespace

import pytest

from kohakuterrarium.core.config.load import build_agent_config
from kohakuterrarium.session.attach.service import attach_agent_to_session
from kohakuterrarium.session.history.replay import (
    normalize_resumable_events,
    replay_conversation,
)
from kohakuterrarium.session.session import Session
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.terrarium.engine.engine import Terrarium
from kohakuterrarium.testing.llm import ScriptedLLM, ScriptEntry


class _SlowSummary(ScriptedLLM):
    """Hold the summary request until the test releases it."""

    def __init__(self):
        super().__init__(["summary of the past"])
        self.asked = asyncio.Event()
        self.release = asyncio.Event()

    async def chat(self, *args, **kwargs):
        self.asked.set()
        await self.release.wait()
        async for chunk in super().chat(*args, **kwargs):
            yield chunk


class _Reviewer:
    config = SimpleNamespace(name="reviewer")


async def _member(engine, tmp_path, name, script):
    config = build_agent_config(
        {
            "name": name,
            "llm": "openai/gpt-5.4",
            "tools": [],
            "input": {"type": "none"},
            "output": {"type": "none"},
            "compact": {"enabled": True, "keep_recent_turns": 1},
        },
        tmp_path,
    )
    return await engine.add_creature(
        config, start=True, io="headless", pwd=tmp_path, llm=ScriptedLLM(script)
    )


def _dialogue(messages):
    return [
        (m["role"], m["content"])
        for m in messages
        if m["role"] in ("user", "assistant")
    ]


def _live(creature):
    return _dialogue(creature.agent.controller.conversation.to_messages())


def _raw(store, name):
    return _dialogue(
        replay_conversation(normalize_resumable_events(store.get_events(name)))
    )


def _types(store, name):
    return [event["type"] for event in store.get_events(name)]


@pytest.fixture
async def engine(tmp_path):
    async with Terrarium(session_dir=tmp_path / "sessions") as running:
        yield running


async def test_round_open_during_a_merge_ends_in_the_merged_store(engine, tmp_path):
    alice = await _member(engine, tmp_path, "alice", ["alice one"])
    slow = ScriptEntry("a reply streamed across the merge", delay_per_chunk=0.05)
    bob = await _member(engine, tmp_path, "bob", ["bob one", slow])
    await alice.run("hello alice", timeout=5)
    await bob.run("hello bob", timeout=5)
    retired = bob.agent.session_store

    turn = asyncio.create_task(bob.run("second", timeout=10))
    while not bob.agent._session_output.open_text():
        await asyncio.sleep(0.01)
    await engine.connect(alice, bob, channel="team")
    merged = bob.agent.session_store
    assert merged is not retired
    await turn

    types = _types(merged, "bob")
    assert types.count("processing_start") == types.count("processing_end") == 2
    assert types.count("assistant_message") == types.count("user_message") == 2
    [_, started] = [
        e["event_id"]
        for e in merged.get_events("bob")
        if e["type"] == "assistant_round_start"
    ]
    [_, finished] = [
        e for e in merged.get_events("bob") if e["type"] == "assistant_message"
    ]
    assert finished["round_start_event_id"] == started
    assert _raw(merged, "bob") == _live(bob)
    assert _live(bob)[-1] == ("assistant", "a reply streamed across the merge")
    chunks = [
        e["content"] for e in merged.get_events("bob") if e["type"] == "text_chunk"
    ]
    assert "".join(chunks) == "bob one" + "a reply streamed across the merge"
    # Nothing was written to the store the creature left.
    readonly = SessionStore.open_readonly(retired.path)
    try:
        assert "processing_end" not in _types(readonly, "bob")[-1:]
        assert len(_types(readonly, "bob")) < len(types)
    finally:
        readonly.close(update_status=False)


async def test_compaction_running_during_a_merge_covers_the_copied_events(
    engine, tmp_path
):
    alice = await _member(engine, tmp_path, "alice", ["alice one"])
    bob = await _member(engine, tmp_path, "bob", ["one", "two", "three", "four"])
    for text in ("a", "b", "c"):
        await alice.run(text, timeout=5)
        await bob.run(text, timeout=5)
    manager = bob.agent.compact_manager
    manager._llm = summary = _SlowSummary()
    assert manager.trigger_compact()
    await asyncio.wait_for(summary.asked.wait(), 5)
    await engine.connect(alice, bob, channel="team")
    summary.release.set()
    while manager.is_compacting:
        await asyncio.sleep(0.01)
    merged = bob.agent.session_store
    assert manager._compact_count == 1

    [compacted] = [
        e for e in merged.get_events("bob") if e["type"] == "compact_complete"
    ]
    covered = [
        e["content"]
        for e in merged.get_events("bob")
        if e["type"] == "user_message"
        and compacted["replaced_from_event_id"]
        <= e["event_id"]
        <= compacted["replaced_to_event_id"]
    ]
    assert covered == ["a", "b"]
    assert _raw(merged, "bob") == _live(bob)
    await bob.run("d", timeout=5)
    assert manager._compact_count == 1
    assert _raw(merged, "bob") == _live(bob)


async def test_compact_count_and_context_cutoff_follow_the_creature(engine, tmp_path):
    alice = await _member(engine, tmp_path, "alice", ["alice one"])
    bob = await _member(engine, tmp_path, "bob", ["one", "two", "three"])
    await alice.run("a", timeout=5)
    await bob.run("before clearing", timeout=5)
    old = bob.agent.session_store
    bob.agent._context_cutoff_event_id = before = old.max_event_id("bob")
    await bob.run("after clearing", timeout=5)
    bob.agent.compact_manager._compact_count = 3

    def said_after(store, event_id):
        return [
            event["content"]
            for event in store.get_events("bob")
            if event["type"] == "user_message" and event["event_id"] > event_id
        ]

    assert said_after(old, before) == ["after clearing"]
    await engine.connect(alice, bob, channel="team")
    merged = bob.agent.session_store
    cutoff = bob.agent._context_cutoff_event_id
    assert bob.agent.compact_manager._compact_count == 3
    assert said_after(merged, cutoff) == ["after clearing"]


async def test_agent_attached_to_a_moving_host_keeps_recording(engine, tmp_path):
    alice = await _member(engine, tmp_path, "alice", ["alice one"])
    bob = await _member(engine, tmp_path, "bob", ["bob one"])
    reviewer = _Reviewer()
    attach_agent_to_session(
        reviewer, Session(bob.agent.session_store, agent=bob.agent), "reviewer"
    )
    output = reviewer._wave_f_attach_state["output"]
    output._record("note", {"content": "before"})
    await engine.connect(alice, bob, channel="team")
    output._record("note", {"content": "after"})
    await output.drain()
    merged = bob.agent.session_store
    assert [e["content"] for e in merged.get_events("bob:attached:reviewer:0")] == [
        "before",
        "after",
    ]
