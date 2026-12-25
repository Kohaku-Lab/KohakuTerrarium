"""What a graph checkpoint writes for creatures whose state is already saved."""

import asyncio
import threading

import pytest

from kohakuterrarium import Terrarium
from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.records.conversation import conversation
from kohakuterrarium.session.store.records.conversation.snapshot import load_records
from kohakuterrarium.terrarium.graph import checkpoint, manifest
from kohakuterrarium.testing.llm import ScriptedLLM

WAIT = 20.0


@pytest.fixture
def writes(monkeypatch):
    """The ``(agent, thread)`` of every whole checkpoint write."""
    seen = []
    write = conversation.save_branch_snapshot

    def record(store, agent, *args, **kwargs):
        seen.append((agent, threading.get_ident()))
        return write(store, agent, *args, **kwargs)

    monkeypatch.setattr(conversation, "save_branch_snapshot", record)
    return seen


async def _creature(engine, name, **kwargs):
    creature = await engine.add_creature(
        AgentConfig(name=name, system_prompt="plain"),
        creature_id=name,
        io="headless",
        **kwargs,
    )
    creature.agent.llm = creature.agent.controller.llm = ScriptedLLM(["one", "two"])
    await creature.wait_restoration_ready()
    return creature


async def _say(creature, text):
    """Run one turn and wait until the creature is between turns again."""
    await creature.run(text, timeout=WAIT)
    async with asyncio.timeout(WAIT):
        while creature.agent.is_processing:
            await asyncio.sleep(0)


def _saved(store, name):
    record = load_records(store, name)[-1]
    texts = [(m["role"], m["content"]) for m in record["messages"][1:]]
    assert store.load_conversation(name) == record["messages"]
    return texts, record


async def test_adding_a_creature_leaves_a_saved_idle_creature_alone(tmp_path, writes):
    async with Terrarium(session_dir=tmp_path) as engine:
        alice = await _creature(engine, "alice")
        await _say(alice, "hello")
        store = alice.agent.session_store
        writes.clear()
        store.append_event("alice", "plugin_hook_timing", {"hook": "late"})
        bob = await _creature(engine, "bob", graph=alice.graph_id)
        assert bob.graph_id == alice.graph_id
        assert len(manifest.load_manifest(store).creatures) == 2
        assert "alice" not in [name for name, _ in writes]
        assert _saved(store, "alice")[0] == [("user", "hello"), ("assistant", "one")]
        assert (
            store.state["alice:snapshot_event_id"]
            >= _saved(store, "alice")[1]["watermark"]
        )


@pytest.mark.parametrize("change", ["message", "event", "prompt", "branch", "compact"])
async def test_any_change_since_the_save_is_written(tmp_path, writes, change):
    async with Terrarium(session_dir=tmp_path) as engine:
        alice = await _creature(engine, "alice")
        await _say(alice, "hello")
        agent, store = alice.agent, alice.agent.session_store
        await checkpoint.checkpoint(engine, alice.graph_id)
        writes.clear()
        match change:
            case "message":
                agent.controller.conversation.append("user", "unrecorded")
            case "event":
                store.append_event("alice", "processing_error", {"error": "late"})
            case "prompt":
                conversation = agent.controller.conversation
                conversation.change(conversation.get_messages()[0], content="CHANGED")
            case "branch":
                agent._branch_id += 1
            case "compact":
                agent.compact_manager._compact_count += 1
        await checkpoint.checkpoint(engine, alice.graph_id)
        assert [name for name, _ in writes] == ["alice"]
        _, record = _saved(store, "alice")
        live = agent.controller.conversation.snapshot_messages()
        assert record["messages"] == live
        assert record["watermark"] == store.max_event_id("alice")
        assert record["path"][-1] == [1, agent._branch_id]


async def test_a_save_by_another_path_is_not_taken_for_the_live_state(tmp_path, writes):
    async with Terrarium(session_dir=tmp_path) as engine:
        alice = await _creature(engine, "alice")
        await _say(alice, "hello")
        store = alice.agent.session_store
        store.save_conversation("alice", [{"role": "user", "content": "other"}])
        writes.clear()
        await checkpoint.checkpoint(engine, alice.graph_id)
        assert [name for name, _ in writes] == ["alice"]
        assert _saved(store, "alice")[0] == [("user", "hello"), ("assistant", "one")]


async def test_resume_writes_the_conversation_off_the_loop(tmp_path, writes):
    async with Terrarium(session_dir=tmp_path) as engine:
        alice = await _creature(engine, "alice")
        await _say(alice, "hello")
        path = alice.agent.session_store.path
    writes.clear()
    async with Terrarium(session_dir=tmp_path) as engine:
        graph_id = await engine.adopt_session(path, llm=ScriptedLLM(["again"]))
        assert threading.get_ident() not in {thread for _, thread in writes}
        assert [name for name, _ in writes] == ["alice"]
        [alice] = engine.list_creatures()
        assert alice.graph_id == graph_id
        texts, _ = _saved(alice.agent.session_store, "alice")
        assert texts == [("user", "hello"), ("assistant", "one")]
        await _say(alice, "more")
        assert _saved(alice.agent.session_store, "alice")[0][-1] == (
            "assistant",
            "again",
        )


async def test_a_failed_early_save_is_reported_by_the_checkpoint(tmp_path, monkeypatch):
    async with Terrarium(session_dir=tmp_path) as engine:
        alice = await _creature(engine, "alice")
        await _say(alice, "hello")
        store = alice.agent.session_store

        def refuse(*_args, **_kwargs):
            raise OSError("disk full")

        with monkeypatch.context() as patch:
            patch.setattr(store, "save_branch_snapshot", refuse)
            await checkpoint.save_beside(engine, alice.graph_id)
            with pytest.raises(manifest.GraphManifestPersistenceError, match="full"):
                await checkpoint.checkpoint(engine, alice.graph_id)
        assert await checkpoint.checkpoint(engine, alice.graph_id)


async def test_a_turn_that_starts_during_the_early_save_wins(tmp_path):
    async with Terrarium(session_dir=tmp_path) as engine:
        alice = await _creature(engine, "alice")
        await _say(alice, "hello")
        store = alice.agent.session_store
        conversation = alice.agent.controller.conversation
        conversation.change(conversation.get_messages()[1], content="CHANGED")
        saving = asyncio.create_task(checkpoint.save_beside(engine, alice.graph_id))
        await _say(alice, "more")
        await saving
        await checkpoint.checkpoint(engine, alice.graph_id)
        texts, _ = _saved(store, "alice")
        assert texts == [
            ("user", "CHANGED"),
            ("assistant", "one"),
            ("user", "more"),
            ("assistant", "two"),
        ]


def test_a_manifest_is_loaded_without_a_scan_of_the_log(tmp_path, monkeypatch):
    store = SessionStore(tmp_path / "s.kohakutr")
    try:
        assert manifest.load_manifest(store) is None
        store.meta[manifest.MANIFEST_KEY] = None
        assert manifest.load_manifest(store) is None
        monkeypatch.setattr(
            store, "discover_agents_from_events", lambda: pytest.fail("scanned")
        )
        store.meta[manifest.MANIFEST_KEY] = {"kind": "other"}
        with pytest.raises(manifest.GraphManifestError):
            manifest.load_manifest(store)
    finally:
        store.close(update_status=False)
