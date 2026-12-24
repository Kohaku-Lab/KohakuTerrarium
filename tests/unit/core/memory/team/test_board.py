"""Unit tests for :mod:`kohakuterrarium.core.memory.team.board`."""

from dataclasses import replace
from types import SimpleNamespace

import pytest

from kohakuterrarium.core.memory.ids import gone_id, new_id
from kohakuterrarium.core.memory.model import TEAM, USER, NoteChange
from kohakuterrarium.core.memory.team.board import (
    ROW_PREFIX,
    TeamBoard,
    TeamHost,
    keep_from_events,
    team_of,
)
from kohakuterrarium.session.store import SessionStore


def _change(name, text, at=1.0, change_id=""):
    change_id = change_id or new_id(TEAM, name)
    return NoteChange(name=name, text=text, by=USER, where=TEAM, at=at, id=change_id)


def _member(board):
    told = []
    view = SimpleNamespace(board=board, noticed=told.append)
    return SimpleNamespace(team_notes=view, told=told)


def _hosted(board, *members, linked=False):
    calls = []
    board.host = TeamHost(
        agents=lambda: list(members),
        linked=lambda: linked,
        changed=lambda: calls.append(1),
    )
    return calls


@pytest.fixture
def store(tmp_path):
    store = SessionStore(str(tmp_path / "s.kohakutr"))
    yield store
    store.close()


def _texts(board):
    return {name: change.text for name, change in board.current().items()}


def test_a_change_is_told_to_everybody_but_its_author():
    board = TeamBoard()
    ada, bob = _member(board), _member(board)
    calls = _hosted(board, ada, bob)
    change = _change("plan", "one")
    board.put(change, ada)
    assert (ada.told, bob.told, calls) == ([], [change], [1])
    other = TeamBoard()
    other.put(_change("api", "x"))
    assert board.join(other.rows())
    assert [c.name for c in ada.told] == ["api"] and len(calls) == 1
    assert not board.join(other.rows()) and len(ada.told) == 1


@pytest.mark.parametrize(
    ("members", "linked", "shared"),
    [(1, False, False), (2, False, True), (1, True, True)],
)
def test_a_team_is_more_than_one_creature_here_or_elsewhere(members, linked, shared):
    board = TeamBoard()
    assert not board.shared()
    _hosted(board, *[_member(board)] * members, linked=linked)
    assert board.shared() is shared


def test_every_note_has_its_row_and_comes_back(store):
    board = TeamBoard()
    board.put(_change("before", "no store yet"))
    board.bind(store)
    plan = _change("a:b", "one", at=2.0)
    board.put(plan)
    board.put(_change("a:b", None, at=3.0, change_id=gone_id(plan.id)))
    keys = {key.decode() if isinstance(key, bytes) else key for key in store.state}
    rows = {key for key in keys if key.startswith("team_note:")}
    assert rows == {"team_note:before", "team_note:a:b"}
    store.state["team_note:broken"] = {"note": "broken"}

    again = TeamBoard()
    member = _member(again)
    _hosted(again, member)
    again.bind(store)
    assert _texts(again) == {"before": "no store yet"}
    assert again.newest("a:b").text is None
    assert member.told == [], "what was saved is no news"


def test_a_board_and_the_file_it_gets_are_joined_in_both(store):
    first, second = TeamBoard(), TeamBoard()
    first.put(_change("api", "A", at=1.0))
    first.bind(store)
    second.put(_change("api", "B", at=2.0))
    second.bind(store)
    assert _texts(second) == {"api": "A", "api-2": "B"}
    assert store.state[f"{ROW_PREFIX}api-2"]["text"] == "B"


def test_a_copy_built_from_events_has_the_team_notes(store):
    first = _change("api", "A", at=1.0)
    second = replace(_change("api", "A2", at=2.0), follows=first.id)
    foreign = _change("api", "B", at=3.0)
    own = replace(_change("plan", "x"), where="session")
    events = [
        {**change.payload(), "type": "memory_changed", "ts": change.at}
        for change in (first, second, foreign, own)
    ]
    keep_from_events(store, [{"type": "text", "content": "x"}, *events[:2]])
    keep_from_events(store, events[2:])
    board = TeamBoard()
    board.bind(store)
    assert _texts(board) == {"api": "A2", "api-2": "B"}


def test_a_closed_file_does_not_lose_the_note(tmp_path):
    store = SessionStore(str(tmp_path / "s.kohakutr"))
    board = TeamBoard()
    board.bind(store)
    store.close()
    board.put(_change("plan", "one"))
    assert _texts(board) == {"plan": "one"}


def test_only_an_agent_in_an_engine_has_a_team():
    assert team_of(SimpleNamespace()) is None
    assert team_of(SimpleNamespace(team_notes=SimpleNamespace(board=None))) is None
    member = _member(TeamBoard())
    assert team_of(member) is member.team_notes
