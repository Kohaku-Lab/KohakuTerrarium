"""Unit tests for :mod:`kohakuterrarium.terrarium.multi_node.away.deleted_channels`."""

from types import SimpleNamespace

from kohakuterrarium.laboratory.delivery.shelf import MessageShelf
from kohakuterrarium.terrarium.multi_node.away.deleted_channels import (
    DeletedChannel,
    DeletedChannels,
)
from kohakuterrarium.terrarium.multi_node.record import (
    HostRecord,
    held_before,
    put_back,
)


def _note(graph_id="g1", name="news", users=("ann", "bob"), team=("g1", "g2")):
    return DeletedChannel(graph_id, name, frozenset(users), frozenset(team))


def _next_process(path):
    """The notes as another process on the same file finds them."""
    shelf = MessageShelf(path)
    notes = DeletedChannels()
    notes.keep_on(shelf.line("channels"))
    shelf.close()
    return notes


def test_notes_are_there_for_the_next_process_until_they_are_settled(tmp_path):
    path = tmp_path / "waiting.db"
    shelf = MessageShelf(path)
    notes = DeletedChannels()
    early, late, other = _note(), _note(name="plans"), _note(graph_id="g2")
    notes.add(early)
    notes.keep_on(shelf.line("channels"))
    notes.add(late)
    notes.add(other)
    assert _next_process(path).of(["g1"]) == [early, late]
    assert _next_process(path).of(["g2"]) == [other]

    notes.settle(early)
    assert _next_process(path).of(["g1", "g2"]) == [late, other]
    notes.forget(["g1", "unknown"])
    assert _next_process(path).of(["g1", "g2"]) == notes.of(["g1", "g2"]) == [other]
    notes.settle(other)
    assert not notes and not _next_process(path)
    shelf.close()


def test_a_channel_deleted_twice_is_noted_once_as_it_was_last(tmp_path):
    path = tmp_path / "waiting.db"
    shelf = MessageShelf(path)
    notes = DeletedChannels()
    notes.keep_on(shelf.line("channels"))
    first, second = _note(), _note(users=("bob",))
    notes.add(first)
    notes.add(second)
    # Carrying out the first one does not settle the second.
    notes.settle(first)
    assert notes.of(["g1"]) == _next_process(path).of(["g1"]) == [second]
    shelf.close()


def test_what_another_process_has_settled_is_not_done_again(tmp_path):
    shelf = MessageShelf(tmp_path / "waiting.db")
    one, other = DeletedChannels(), DeletedChannels()
    one.keep_on(shelf.line("channels"))
    one.add(_note())
    one.add(_note(name="plans"))
    other.keep_on(shelf.line("channels"))
    other.settle(other.of(["g1"])[0])
    assert one.of(["g1"]) == [_note(name="plans")]
    assert len(one) == 1
    shelf.close()


def test_what_cannot_be_read_does_not_hide_the_other_notes(tmp_path):
    shelf = MessageShelf(tmp_path / "waiting.db")
    line = shelf.line("channels")
    line.put({"graph_id": "g1"})
    line.put(_note().to_data())
    notes = DeletedChannels()
    notes.keep_on(line)
    assert notes.of(["g1"]) == [_note()]
    shelf.close()


def test_a_resume_that_failed_leaves_the_notes_of_the_graph():
    service = SimpleNamespace(_record=HostRecord())
    notes = service._record.deleted_channels
    notes.add(_note())
    before = held_before(service, "g1")
    service._record.forget(["g1"])
    assert not notes
    put_back(service, before)
    assert notes.of(["g1"]) == [_note()]
