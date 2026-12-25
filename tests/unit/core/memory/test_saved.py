"""Unit tests for :mod:`kohakuterrarium.core.memory.saved`."""

from contextlib import closing

import pytest

from kohakuterrarium.core.memory.model import CREATURE, EARLIER, USER
from kohakuterrarium.core.memory.saved import restore_scratchpad
from kohakuterrarium.core.scratchpad import Scratchpad
from kohakuterrarium.session.store import SessionStore
from tests.helpers.creatures.pearl_agents import RecordedAgent


@pytest.fixture
def store(tmp_path):
    with closing(SessionStore(tmp_path / "s.kohakutr")) as store:
        yield store


def _restored(store) -> Scratchpad:
    pad = Scratchpad()
    restore_scratchpad(store, "alice", pad)
    return pad


def _texts(pad, pairs=None):
    return {name: note.text for name, note in pad.notes.at(pairs).items()}


@pytest.fixture(params=["digest", "events"])
def source(request, monkeypatch):
    """Read once through the event digest and once through the whole log."""
    if request.param == "events":
        real = SessionStore.event_digest

        def incomplete(self, agent):
            digest = real(self, agent)
            digest.complete = False
            return digest

        monkeypatch.setattr(SessionStore, "event_digest", incomplete)
    return request.param


async def test_every_branch_and_what_was_seen_come_back(store, source):
    agent = RecordedAgent(store)
    pad = Scratchpad()

    def record(name, text, by):
        change = pad.notes.write(name, text, by)
        change = type(change).from_event(
            {
                **change.payload(),
                "turn_index": None if by == USER else agent._turn_index,
                "branch_id": None if by == USER else agent._branch_id,
            }
        )
        agent.recorder.record_note(change)
        return change

    record("plan", "one", CREATURE)
    agent.at(2, 1, [(1, 1)])
    record("plan", "left", CREATURE)
    agent.at(2, 2, [(1, 1)])
    record("plan", "right", CREATURE)
    wish = record("wish", "typed", USER)
    agent.recorder.record_notes_seen([wish.id], (2, 2))
    await agent.recorder.drain()

    back = _restored(store)
    assert _texts(back, {(1, 1), (2, 1)}) == {"plan": "left", "wish": "typed"}
    assert _texts(back, {(1, 1), (2, 2)}) == {"plan": "right", "wish": "typed"}
    assert back.notes.current()["plan"].by == CREATURE
    assert back.notes.has_seen(back.notes.get("wish"))


def test_an_older_session_keeps_its_notes_on_every_branch(store):
    store.save_state(
        "alice",
        scratchpad={
            "plan": "ship",
            "skills.enabled": '{"a": false}',
            "__private__": "no",
        },
    )
    pad = _restored(store)
    assert _texts(pad, {(7, 3)}) == {"plan": "ship"}
    assert pad.notes.get("plan").by == EARLIER
    assert pad.get("skills.enabled") == '{"a": false}'
    assert "__private__" not in pad


async def test_a_deleted_note_of_an_older_session_stays_deleted(store):
    store.save_state("alice", scratchpad={"plan": "ship", "other": "x"})
    pad = _restored(store)
    pad.notes.delete("plan", USER)
    (gone,) = [c for c in pad.notes.changes_by(USER)]
    recorder = RecordedAgent(store).recorder
    recorder.record_note(gone)
    await recorder.drain()
    store.save_state("alice", scratchpad=pad.to_dict(), notes=pad.saved_entries())

    again = _restored(store)
    assert _texts(again) == {"other": "x"}


def test_a_session_without_any_gives_an_empty_pad(store):
    assert len(_restored(store)) == 0


@pytest.mark.parametrize("settled", [True, False])
def test_the_log_is_left_alone_only_when_nothing_was_ever_noted(
    store, monkeypatch, settled
):
    reads = []
    real = SessionStore.event_digest
    monkeypatch.setattr(
        SessionStore,
        "event_digest",
        lambda self, agent: reads.append(agent) or real(self, agent),
    )
    pad = Scratchpad()
    store.save_state("alice", notes=pad.saved_entries())
    restore_scratchpad(store, "alice", Scratchpad(), settled=settled)
    assert bool(reads) is not settled

    pad.notes.write("plan", "x", CREATURE)
    store.save_state("alice", notes=pad.saved_entries())
    reads.clear()
    restore_scratchpad(store, "alice", Scratchpad(), settled=settled)
    assert reads == ["alice"]
