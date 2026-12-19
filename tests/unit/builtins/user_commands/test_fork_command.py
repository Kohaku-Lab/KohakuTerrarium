"""Unit tests for the /fork command."""

import asyncio
from pathlib import Path
from types import SimpleNamespace

import pytest

from kohakuterrarium.builtins.user_commands.fork import ForkCommand
from kohakuterrarium.modules.user_command.base import UserCommandContext
from kohakuterrarium.session.store import SessionStore
from tests.helpers.loop_witness import LoopWitness


@pytest.fixture
def store(tmp_path):
    store = SessionStore(str(tmp_path / "parent.kohakutr"))
    store.append_event("alice", "user_message", {"content": "one"}, turn_index=1)
    store.append_event("alice", "user_message", {"content": "two"}, turn_index=2)
    yield store
    store.close(update_status=False)


def _context(store):
    agent = SimpleNamespace(config=SimpleNamespace(name="alice"), session_store=store)
    return UserCommandContext(agent=agent)


async def test_fork_reads_and_copies_the_log_off_the_loop(store, monkeypatch):
    witness = LoopWitness(asyncio.get_running_loop())
    get_events, fork = store.get_events, store.fork

    def observed_get_events(*args, **kwargs):
        witness.observe()
        return get_events(*args, **kwargs)

    def observed_fork(*args, **kwargs):
        witness.observe()
        return fork(*args, **kwargs)

    monkeypatch.setattr(store, "get_events", observed_get_events)
    monkeypatch.setattr(store, "fork", observed_fork)

    result = await ForkCommand().execute("--name kid", _context(store))

    assert len(witness.results) == 2
    assert witness.never_blocked
    assert result.error is None
    child_path = Path(result.output.splitlines()[0].split(" → ")[1])
    assert result.output.startswith("Forked at event 2 → ")
    assert child_path.parent == Path(store.path).parent
    assert child_path.name.startswith("parent-kid.kohakutr")
    child = SessionStore(str(child_path))
    try:
        assert [e["content"] for e in child.get_events("alice")] == ["one", "two"]
        assert child.meta["name"] == "kid"
    finally:
        child.close(update_status=False)


async def test_fork_at_an_explicit_event_keeps_only_earlier_history(store):
    result = await ForkCommand().execute("1", _context(store))

    child_path = result.output.splitlines()[0].split(" → ")[1]
    child = SessionStore(child_path)
    try:
        assert [e["content"] for e in child.get_events("alice")] == ["one"]
    finally:
        child.close(update_status=False)


async def test_fork_failure_is_reported_and_leaves_no_child(store):
    result = await ForkCommand().execute("0 --name kid", _context(store))

    assert result.error.startswith("Fork failed: at_event_id must be >= 1")
    assert [p.name for p in Path(store.path).parent.glob("parent-kid*")] == []


async def test_fork_without_events_is_refused(tmp_path):
    empty = SessionStore(str(tmp_path / "empty.kohakutr"))
    try:
        result = await ForkCommand().execute("", _context(empty))
    finally:
        empty.close(update_status=False)

    assert result.error == "No events to fork from."
