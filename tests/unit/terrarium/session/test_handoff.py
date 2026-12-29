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
from kohakuterrarium.terrarium.creature.naming import record_key, rename_creature
from kohakuterrarium.terrarium.engine.engine import Terrarium
from kohakuterrarium.testing.llm import ScriptedLLM

from tests.helpers.waiting import wait_until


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


class _PausedReply(ScriptedLLM):
    """Stop inside the second reply until the test releases it."""

    def __init__(self, first):
        super().__init__([first, "a reply streamed across the merge"])
        self.release = asyncio.Event()

    async def chat(self, *args, **kwargs):
        second = self.call_count == 1
        async for chunk in super().chat(*args, **kwargs):
            yield chunk
            if second:
                await self.release.wait()


class _Reviewer:
    config = SimpleNamespace(name="reviewer")


async def _member(engine, tmp_path, name, script):
    llm = ScriptedLLM(script) if isinstance(script, list) else script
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
        config, start=True, io="headless", pwd=tmp_path, llm=llm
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
    paused = _PausedReply("bob one")
    bob = await _member(engine, tmp_path, "bob", paused)
    await alice.run("hello alice", timeout=30)
    await bob.run("hello bob", timeout=30)
    retired = bob.agent.session_store

    turn = asyncio.create_task(bob.run("second", timeout=10))
    while not bob.agent._session_output.open_text():
        await asyncio.sleep(0.01)
    await engine.connect(alice, bob, channel="team")
    merged = bob.agent.session_store
    assert merged is not retired
    paused.release.set()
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
        await alice.run(text, timeout=30)
        await bob.run(text, timeout=30)
    manager = bob.agent.compact_manager
    manager._llm = summary = _SlowSummary()
    assert manager.trigger_compact()
    await asyncio.wait_for(summary.asked.wait(), 30)
    await engine.connect(alice, bob, channel="team")
    summary.release.set()
    while manager.is_compacting:
        await asyncio.sleep(0.01)
    merged = bob.agent.session_store
    assert manager._compact_count == 1

    def compactions() -> list[dict]:
        return [e for e in merged.get_events("bob") if e["type"] == "compact_complete"]

    # The store writes in a thread of its own.
    await wait_until(compactions, what="the compaction in the joined log")
    [compacted] = compactions()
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
    await bob.run("d", timeout=30)
    assert manager._compact_count == 1
    assert _raw(merged, "bob") == _live(bob)


async def test_compact_count_and_context_cutoff_follow_the_creature(engine, tmp_path):
    alice = await _member(engine, tmp_path, "alice", ["alice one"])
    bob = await _member(engine, tmp_path, "bob", ["one", "two", "three"])
    await alice.run("a", timeout=30)
    await bob.run("before clearing", timeout=30)
    old = bob.agent.session_store
    bob.agent._context_cutoff_event_id = before = old.max_event_id("bob")
    await bob.run("after clearing", timeout=30)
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


async def test_what_is_open_follows_a_creature_whose_record_key_changes(
    engine, tmp_path
):
    lead = await _member(engine, tmp_path, "alice", ["lead one"])
    rename_creature(engine, lead, "lead")
    paused = _PausedReply("alice one")
    alice = await _member(engine, tmp_path, "alice", paused)
    await lead.run("hello lead", timeout=30)
    await alice.run("hello alice", timeout=30)
    old = alice.agent.session_store
    reviewers = []
    for host in (lead, alice):
        reviewer = _Reviewer()
        attach_agent_to_session(
            reviewer, Session(host.agent.session_store, agent=host.agent), "reviewer"
        )
        reviewers.append(reviewer._wave_f_attach_state["output"])
        reviewers[-1]._record("note", {"content": f"{host.name} before"})
    alice.agent._context_cutoff_event_id = old.max_event_id("alice")

    turn = asyncio.create_task(alice.run("second", timeout=10))
    while not alice.agent._session_output.open_text():
        await asyncio.sleep(0.01)
    await engine.connect(lead, alice, channel="team")
    paused.release.set()
    await turn
    for host, output in zip((lead, alice), reviewers):
        output._record("note", {"content": f"{host.name} after"})
        await output.drain()

    merged, key = alice.agent.session_store, record_key(alice)
    assert (record_key(lead), key) == ("alice", alice.creature_id)
    events = merged.get_events(key)
    [_, started] = [e for e in events if e["type"] == "assistant_round_start"]
    [_, finished] = [e for e in events if e["type"] == "assistant_message"]
    assert finished["round_start_event_id"] == started["event_id"]
    assert _raw(merged, key) == _live(alice)
    assert _raw(merged, "alice") == _live(lead)
    cutoff = alice.agent._context_cutoff_event_id
    after = [e for e in events if e["event_id"] > cutoff]
    assert [e["content"] for e in after if e["type"] == "user_message"] == ["second"]
    for name, host in (("alice", lead), (key, alice)):
        noted = merged.get_events(f"{name}:attached:reviewer:0")
        assert [e["content"] for e in noted] == [
            f"{host.name} before",
            f"{host.name} after",
        ]
