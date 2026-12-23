"""Unit tests for :mod:`kohakuterrarium.core.memory.team.record`."""

from itertools import permutations

import pytest

from kohakuterrarium.core.memory.ids import gone_id, new_id, split_id
from kohakuterrarium.core.memory.model import (
    MAX_NAME_CHARS,
    TEAM,
    USER,
    NoteChange,
    check_name,
)
from kohakuterrarium.core.memory.team.record import (
    MAX_AFTER,
    TeamRecord,
    join_records,
)


def _record(name, text, at, change_id=""):
    change_id = change_id or new_id(TEAM, name)
    return TeamRecord(
        NoteChange(name=name, text=text, by=USER, where=TEAM, at=at, id=change_id)
    )


def _next(record, text, at):
    name = record.change.name
    end = gone_id(record.change.id) if text is None else ""
    return record.followed_by(_record(name, text, at, end).change)


def _join(*boards):
    joined = {}
    for board in boards:
        joined = join_records(joined, board)
    return joined


def _texts(joined):
    return {name: record.change.text for name, record in joined.items()}


def test_a_record_survives_its_row():
    record = _next(_record("a:b", "one", 1.0), "two", 2.5)
    row = record.to_row()
    assert TeamRecord.from_row(row) == record
    for broken in (None, {}, {**row, "change_id": "n1"}, {**row, "note": None}):
        assert TeamRecord.from_row(broken) is None


def test_a_later_text_replaces_the_one_it_was_written_after():
    old = _record("plan", "old", 5.0)
    # The clock of the other machine is behind.
    new = _next(old, "new", 1.0)
    gone = _next(new, None, 2.0)
    assert _texts(_join([old], [new])) == _texts(_join([new], [old])) == {"plan": "new"}
    assert (
        _texts(_join([gone], [old])) == _texts(_join([new], [gone])) == {"plan": None}
    )


@pytest.mark.parametrize("later", [2.0, 1.0], ids=["later", "same time"])
def test_a_new_name_is_one_a_creature_can_use(later):
    name = "n" * MAX_NAME_CHARS
    boards = [[_record(name, text, at)] for at, text in ((1.0, "A"), (later, "B"))]
    joined = _join(*boards)
    assert joined == _join(*reversed(boards)) == _join(joined.values(), *boards)
    assert sorted(_texts(joined).values()) == ["A", "B"]
    assert [check_name(each) for each in joined] == list(joined)


def test_two_texts_of_one_name_both_stay():
    first, later = _record("api", "A", 1.0), _record("api", "B", 2.0)
    taken = _record("api-2", "C", 0.5)
    joined = _join([later], [first])
    assert _texts(joined) == {"api": "A", "api-2": "B"}
    assert split_id(joined["api-2"].change.id)[1] == split_id(later.change.id)[1]
    assert _texts(_join([first, taken], [later])) == {
        "api": "A", "api-2": "C", "api-3": "B",
    }  # fmt: skip


def test_boards_agree_in_whatever_order_and_however_often_they_join():
    base = _record("api", "base", 1.0)
    boards = [
        [_next(base, "A", 3.0), _record("x", "one", 2.0)],
        [_next(base, "B", 4.0), _record("x", "one", 1.0)],
        [base, _record("y", "z", 1.0)],
    ]
    seen = [_join(*order) for order in permutations(boards)]
    for joined in seen:
        assert _texts(joined) == {"api": "A", "api-2": "B", "x": "one", "y": "z"}
        ids = {n: r.change.id for n, r in joined.items()}
        assert ids == {n: r.change.id for n, r in seen[0].items()}
        # A machine that was away comes back with what it had.
        for board in boards:
            again = _join(joined.values(), board)
            assert _texts(again) == _texts(joined)


def test_a_renamed_note_that_was_changed_or_deleted_does_not_come_back():
    first, later = _record("api", "A", 1.0), _record("api", "B", 2.0)
    joined = _join([first], [later])
    for text in ("C", None):
        went_on = {**joined, "api-2": _next(joined["api-2"], text, 3.0)}
        again = join_records(went_on, [later])
        assert _texts(again) == {"api": "A", "api-2": text}


def test_a_deletion_loses_against_a_text_it_does_not_know():
    gone = _next(_record("plan", "old", 1.0), None, 9.0)
    other = _record("plan", "other", 2.0)
    assert _texts(_join([gone], [other])) == _texts(_join([other], [gone]))
    assert _join([gone], [other])["plan"].change.text == "other"


def test_only_so_many_former_changes_are_remembered():
    record = _record("log", "0", 0.0)
    for i in range(MAX_AFTER + 9):
        before, record = record, _next(record, str(i), float(i))
    assert len(record.after) == MAX_AFTER and record.after[0] == before.change.id
