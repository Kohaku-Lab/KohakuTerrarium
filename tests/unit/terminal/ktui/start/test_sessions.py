"""Unit tests for :mod:`kohakuterrarium.terminal.ktui.start.sessions`: the saved sessions listed."""

import os
import time

import pytest

from kohakuterrarium.session import run_state
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.studio.persistence.projects import mark_sessions
from kohakuterrarium.studio.sessions.live import live_sessions
from kohakuterrarium.terminal.ktui.palette.rank import found
from kohakuterrarium.terminal.ktui.remote.saved import entry_of
from kohakuterrarium.terminal.ktui.start import sessions
from kohakuterrarium.terminal.ktui.start.sessions import (
    recent_sessions,
    saved_name,
    saved_sessions,
    without,
)


def _session(folder, name, messages=(), meta=None, age=0.0):
    path = folder / f"{name}.kohakutr"
    store = SessionStore(path)
    store.init_meta(name, "agent", "creatures/coder", str(folder), ["coder"])
    if messages:
        store.save_conversation(
            "coder", [{"role": r, "content": c} for r, c in messages]
        )
    for key, value in (meta or {}).items():
        store.meta[key] = value
    store.close()
    os.utime(path, (time.time() - age,) * 2)
    return path


def test_a_session_says_what_it_is_about_who_and_how_far_then_when(
    monkeypatch, tmp_path
):
    monkeypatch.setenv("KT_SESSION_DIR", str(tmp_path))
    talk = [
        ("user", "why does the limiter drop calls"),
        ("assistant", "the window is off by one"),
        ("user", "fix it"),
        ("assistant", "done, see window.py"),
    ]
    _session(tmp_path, "s-old", talk, {"name": "Limiter bug"}, age=7200)
    summed = {"summary": {"text": "A cache for the index", "source": "model"}}
    _session(tmp_path, "s-mid", talk[:2], summed, age=600)
    _session(tmp_path, "s-new", talk[:2])
    empty = _session(tmp_path, "s-none", age=90000)

    new, mid, old, none = saved_sessions()
    assert (new.name, new.about) == (talk[0][1], "coder · 1 turn")
    assert (mid.name, mid.kind) == ("A cache for the index", "10m ago")
    assert (old.name, old.about, old.kind) == (
        "Limiter bug",
        "coder · 2 turns",
        "2h ago",
    )
    assert (none.name, none.about) == ("s-none", "coder · nothing said yet")
    assert none.action == str(empty)

    # each is found by what the list calls it, and by its file
    called = {"Limiter Bug": "s-old", new.name: "s-new", mid.name: "s-mid"}
    assert {said: saved_name(said) for said in called} == called
    assert saved_name("s-none") == "s-none" and saved_name("fix it") == ""

    # words said in it find a session whose name does not have them
    assert found([new, mid, old, none], "window.py") == [old]

    # Pinned ones stand first, those put away last; words still find them.
    mark_sessions(["s-old"], {"pinned": True})
    mark_sessions(["s-new", "s-mid"], {"hidden": True})
    shown = [(entry.action, entry.apart) for entry in saved_sessions()]
    assert shown == [
        (old.action, False),
        (none.action, False),
        (new.action, True),
        (mid.action, True),
    ]
    assert [entry.action for entry in found(saved_sessions(), "cache")] == [mid.action]
    assert new.action not in {entry.action for entry in found(saved_sessions(), "")}


def test_a_team_and_a_long_name_are_found_as_the_list_shows_them(monkeypatch, tmp_path):
    monkeypatch.setenv("KT_SESSION_DIR", str(tmp_path))
    team = [{"on_node": "_host", "sid": "s-a"}, {"on_node": "w1", "sid": "s-b"}]
    both = {"name": "Limiter bug", "cluster_members": team}
    _session(tmp_path, "s-a", meta=both)
    _session(tmp_path, "s-b", meta=both, age=60)
    _session(tmp_path, "s-long", [("user", "why does the limiter drop calls " * 4)])

    called = [entry.name for entry in saved_sessions()]
    assert len(called) == 2
    assert {saved_name(name) for name in called} == {"s-a", "s-long"}


def test_a_session_of_long_ago_is_found_by_its_words(monkeypatch, tmp_path):
    """The list had the newest sixty: the others could not be reached from ktui."""
    monkeypatch.setenv("KT_SESSION_DIR", str(tmp_path))
    monkeypatch.setattr(sessions, "RECENT", 2)
    said = ("a walrus", "a limiter", "the weather")
    paths = [
        _session(tmp_path, f"s-{age}", [("user", text)], age=age * 60)
        for age, text in enumerate(said)
    ]
    assert [e.action for e in found(saved_sessions(), "weather")] == [str(paths[2])]
    assert len(recent_sessions()[0]) == 2


def test_no_folder_and_an_unreadable_file(monkeypatch, tmp_path):
    monkeypatch.setenv("KT_SESSION_DIR", str(tmp_path / "none"))
    assert saved_sessions() == []
    monkeypatch.setenv("KT_SESSION_DIR", str(tmp_path))
    broken = tmp_path / "broken.kohakutr"
    broken.write_bytes(b"not a session")
    (entry,) = saved_sessions()
    assert entry.name == "broken" and entry.action == str(broken)


def test_a_joined_session_is_found_under_the_one_it_went_into(monkeypatch, tmp_path):
    monkeypatch.setenv("KT_SESSION_DIR", str(tmp_path))
    team = _session(tmp_path, "team", [("user", "plan the trip")])
    into = {
        "kind": "merge",
        "state": "ready",
        "targets": [{"path": str(team), "conversation_id": "c"}],
    }
    said = [("user", "only a walrus knows")]
    alone = _session(tmp_path, "alone", said, {"resume_successor": into}, age=60)
    _session(tmp_path, "older", age=120)
    first, second = saved_sessions(limit=2)
    assert (first.action, second.name) == (str(team), "older")
    assert found([second, first], "walrus") == [first]
    team.unlink()
    assert str(alone) in [entry.action for entry in saved_sessions()]


def test_a_converted_session_is_listed_once_by_its_new_file(monkeypatch, tmp_path):
    monkeypatch.setenv("KT_SESSION_DIR", str(tmp_path))
    old = _session(tmp_path, "s", meta={"name": "Before"}, age=7200)
    new = tmp_path / "s.kohakutr-v4"
    _session(tmp_path, "later", meta={"name": "Now"}).rename(new)
    (tmp_path / "nameless.kohakutr-v4").write_bytes(b"not a session")
    entries = {entry.name: entry.action for entry in saved_sessions()}
    assert entries.pop("nameless").endswith("nameless.kohakutr-v4")
    assert entries == {"Now": str(new)} and old.exists()
    # who goes on with it since before it was converted is not offered it again
    left = without(str(old), saved_sessions())
    assert [entry.name for entry in left] == ["nameless"]


def test_all_that_waits_in_a_session_is_counted(monkeypatch, tmp_path):
    monkeypatch.setenv("KT_SESSION_DIR", str(tmp_path))
    monkeypatch.setattr(run_state, "BOOT_ID", "one")
    path = tmp_path / "s.kohakutr"
    store = SessionStore(path)
    store.init_meta("s", "agent", "creatures/coder", str(tmp_path), ["coder"])
    run_state.set_lifecycle(store, live=True)
    run_state.write_run(store, "coder", run_state.STARTED)
    store.note_open_questions("coder", [{"id": "q", "text": "Which?", "wait": False}])
    store.note_stopped_drives({"coder": [{"drive_id": "d", "at": "", "title": "Go"}]})
    store.close(update_status=False)
    live = live_sessions()
    live.add(path, session_id="s", session_dir=str(tmp_path), boot_id="one")
    monkeypatch.setattr(run_state, "BOOT_ID", "two")

    def told(waits=None):
        (entry,) = saved_sessions(waits=waits)
        return entry.about.split(" · ")[0]

    # A server that starts goes on with the turn; without that it waits for the user.
    assert told() == "2 for you to decide"
    monkeypatch.setenv("KT_AUTO_RESUME", "0")
    assert told() == "3 for you to decide"
    # What a server says of the session goes before its file.
    assert told({"s": 1}) == "1 for you to decide"
    assert told({"s": 0}) == "coder"
    monkeypatch.setattr(run_state, "BOOT_ID", "one")
    store = SessionStore(path)
    run_state.set_lifecycle(store, live=False, stop_reason=run_state.STOP_USER)
    store.close(update_status=False)
    monkeypatch.setattr(run_state, "BOOT_ID", "two")
    assert told() == "2 for you to decide"


HERE, FAR = {"name": "a", "node_id": ""}, {"name": "b", "node_id": "desk"}


@pytest.mark.parametrize(
    "row, about",
    [
        ({"creatures": ["a", "b", "c", "d"]}, "a, b, c +1 · 2 turns"),
        ({"parts": [HERE, FAR]}, "2 turns · partly on desk"),
        ({"parts": [FAR]}, "2 turns · on desk"),
        ({"given": {"by": "mika"}}, "from mika · 2 turns"),
        ({"to_decide": 3, "questions": [{}]}, "3 for you to decide · 2 turns"),
    ],
)
def test_a_session_of_a_server_says_who_is_in_it_where_and_from_whom(row, about):
    given = {"name": "s", "title": "Labels", "turn_count": 2, **row}
    assert entry_of(given).about == about
