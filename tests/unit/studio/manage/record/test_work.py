"""``studio/manage/record/work.py``."""

import pytest

from kohakuterrarium.errors import InvalidRequestError, NotFoundError
from kohakuterrarium.studio.manage.record.work import WorkList


def test_entries_change_and_survive(tmp_path):
    work = WorkList(tmp_path / "work.json")
    mine = work.add(" tidy up ", now=1, by="gem", state="idea")
    theirs = work.add("fix it", now=2, by="user")
    work.change(mine.id, now=3, by="gem", state="done", note="tidy")
    work.woken(theirs.id, 9)
    again = WorkList(tmp_path / "work.json")
    assert [i.id for i in again] == ["g1", "g2"]
    assert (again.get("g1").what, again.get("g1").note) == ("tidy up", "tidy")
    assert [(i.id, i.source, i.woken_until) for i in again.open()] == [
        ("g2", "user", 9)
    ]


def test_a_rule_has_no_times_before_it_was_given(tmp_path):
    work = WorkList(tmp_path / "work.json")
    rule = {"kind": "daily", "at": "09:00"}
    item = work.add("look", now=5, by="user", wake=rule)
    assert item.woken_until == 5
    work.change(item.id, now=7, by="gem", note="x")
    assert item.woken_until == 5
    work.change(item.id, now=8, by="gem", wake=rule)
    assert item.woken_until == 8


def test_ids_are_not_used_twice(tmp_path):
    work = WorkList(tmp_path / "work.json")
    work.add("one", now=0, by="gem")
    work.remove("g1")
    assert WorkList(tmp_path / "work.json").add("two", now=0, by="gem").id == "g2"


def test_refusals_change_nothing(tmp_path):
    work = WorkList(tmp_path / "work.json")
    work.add("one", now=0, by="gem")
    with pytest.raises(InvalidRequestError):
        work.add("  ", now=0, by="gem")
    with pytest.raises(InvalidRequestError, match="flying"):
        work.change("g1", now=0, by="gem", state="flying", what="x")
    with pytest.raises(InvalidRequestError):
        work.change("g1", now=0, by="gem", what=" ")
    with pytest.raises(NotFoundError):
        work.change("g7", now=0, by="gem", what="x")
    assert [(i.id, i.what, i.state) for i in work] == [("g1", "one", "open")]


def test_only_finished_entries_are_forgotten(tmp_path):
    work = WorkList(tmp_path / "work.json")
    for state in ("done", "open", "done"):
        work.add("x", now=0, by="gem", state=state)
    work.change("g3", now=50, by="gem", note="later")
    work.forget_finished(10)
    assert [i.id for i in work] == ["g2", "g3"]


def test_an_entry_names_its_session_in_every_format(tmp_path):
    work = WorkList(tmp_path / "work.json")
    work.add("one", now=0, by="gem", session_path="/s/a.kohakutr.v3")
    work.add("two", now=0, by="gem", session_path="")
    again = WorkList(tmp_path / "work.json")
    assert [i.session_path for i in again] == ["/s/a.kohakutr", ""]
