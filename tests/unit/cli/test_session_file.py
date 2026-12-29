"""Unit tests for :mod:`kohakuterrarium.cli.session_file`."""

import os

import pytest

from kohakuterrarium.cli import session_file
from kohakuterrarium.cli.resume.there import resume_there
from kohakuterrarium.cli.session_file import (
    none_fits,
    resolve_session,
    row_of,
    session_dir,
)
from kohakuterrarium.session.given import given_by
from kohakuterrarium.session.store import SessionStore

from tests.helpers.sessions.old_sessions import OLD_FORMAT


@pytest.fixture
def saved(monkeypatch, tmp_path):
    """Three sessions, the oldest first; ``dog`` is of the older file type."""
    monkeypatch.setenv("KT_SESSION_DIR", str(tmp_path))
    paths = [tmp_path / n for n in ("cat_one.kohakutr", "cat_two.kohakutr", "dog.kt")]
    store = SessionStore(paths[0])
    store.init_meta("s", "agent", "@pkg/creatures/tabby", str(tmp_path), ["cat"])
    store.meta["format_version"] = OLD_FORMAT
    store.close()
    for age, path in enumerate(paths):
        path.touch()
        os.utime(path, (100 + age, 100 + age))
    return paths


def _answers(monkeypatch, *said):
    left = list(said)
    monkeypatch.setattr("builtins.input", lambda prompt="": left.pop(0))


def test_the_folder_named_by_the_environment_comes_first(monkeypatch, tmp_path):
    monkeypatch.setattr(session_file, "config_dir", lambda: tmp_path / "config")
    monkeypatch.setenv("KT_SESSION_DIR", str(tmp_path / "own"))
    assert session_dir() == tmp_path / "own"
    monkeypatch.delenv("KT_SESSION_DIR")
    assert session_dir() == tmp_path / "config" / "sessions"


def test_the_last_one_is_the_newest_of_both_file_types(saved):
    assert resolve_session(None, last=True) == saved[2]


def test_a_server_that_ends_does_not_change_which_session_was_last(
    monkeypatch, tmp_path
):
    monkeypatch.setenv("KT_SESSION_DIR", str(tmp_path))
    names = ["first", "last", "other"]
    for minute, name in zip((1, 3, 2), names):
        store = SessionStore(tmp_path / f"{name}.kohakutr")
        store.init_meta("s", "agent", "@pkg/creatures/tabby", str(tmp_path), ["cat"])
        store.meta["last_active"] = f"2026-01-01T00:0{minute}:00+00:00"
        store.close(update_status=False)
    # It writes to every file it has open, in any order.
    for age, name in enumerate(names):
        os.utime(tmp_path / f"{name}.kohakutr", (2e9 + age, 2e9 + age))
    assert resolve_session(None, last=True).stem == "last"


def test_a_path_a_name_and_a_part_of_it_find_the_session(saved):
    assert resolve_session(str(saved[0])) == saved[0]
    assert resolve_session("cat_two.kohakutr") == saved[1]
    assert resolve_session("dog") == saved[2]
    assert resolve_session("two") == saved[1]
    assert resolve_session("bird") is None


def test_several_matches_are_asked_about(saved, monkeypatch, capsys):
    _answers(monkeypatch, "2", "7")
    assert resolve_session("cat") == saved[0], "the newest is listed first"
    said = capsys.readouterr().out
    assert "Several sessions match 'cat'" in said
    assert "2. cat_one  1970-01-01" in said and "tabby" in said
    assert resolve_session("cat") is None


def test_without_a_name_the_recent_ones_are_listed(saved, monkeypatch, capsys):
    before = saved[0].stat().st_mtime
    _answers(monkeypatch, "1", "", "cat_t", "9")
    assert resolve_session(None) == saved[2]
    assert resolve_session(None) == saved[2], "enter alone takes the newest"
    assert resolve_session(None) == saved[1]
    assert resolve_session(None) is None
    said = capsys.readouterr().out
    assert said.index("1. dog") < said.index("3. cat_one")
    assert saved[0].stat().st_mtime == before


def test_a_title_finds_its_session_and_two_of_the_same_are_asked_about(
    saved, tmp_path, monkeypatch, capsys
):
    titled = {"a": "Fix the login", "b": "Shopping", "c": "shopping", "d": "Shopping 2"}
    files = {}
    for age, (stem, title) in enumerate(titled.items()):
        files[stem] = tmp_path / f"graph_{stem}.kohakutr"
        store = SessionStore(files[stem])
        store.init_meta("s", "agent", "@pkg/creatures/tabby", str(tmp_path), ["cat"])
        store.meta["name"] = title
        store.close()
        os.utime(files[stem], (200 + age, 200 + age))
    # A folder of the same name is not a session.
    monkeypatch.chdir(tmp_path)
    (tmp_path / "Fix the login").mkdir()
    assert resolve_session("Fix the login") == files["a"]
    assert resolve_session("login") == files["a"]
    _answers(monkeypatch, "2", "", "x")
    assert resolve_session("Shopping") == files["b"]
    said = capsys.readouterr().out
    assert "1. shopping  graph_c" in said and "2. Shopping  graph_b" in said
    assert "Shopping 2" not in said
    assert resolve_session("shopping") is None and resolve_session("shop") is None


def test_a_session_without_a_title_is_found_by_what_the_lists_show(
    saved, tmp_path, monkeypatch, capsys
):
    said = {"a": ["Write a shopping list", "Thank you"], "b": ["Book a train"]}
    files = {}
    for stem, asked in said.items():
        files[stem] = tmp_path / f"graph_{stem}.kohakutr"
        store = SessionStore(files[stem])
        store.init_meta("s", "agent", "@pkg/creatures/tabby", str(tmp_path), ["cat"])
        talk = [{"role": "user", "content": text} for text in asked]
        store.save_conversation("cat", talk)
        store.close()
    assert resolve_session("Write a shopping list") == files["a"]
    assert resolve_session("train") == files["b"]
    assert resolve_session("Write a shop…") == files["a"]
    _answers(monkeypatch, "")
    resolve_session(None)
    assert "Write a shopping list  graph_a" in capsys.readouterr().out


def test_a_pearl_that_somebody_gave_is_never_the_session_to_go_on_with(
    monkeypatch, tmp_path, capsys
):
    monkeypatch.setenv("KT_SESSION_DIR", str(tmp_path))
    files = {}
    for minute, name in enumerate(("chat", "pearl_a1234567", "pearl_b1234567")):
        files[name] = tmp_path / f"{name}.kohakutr"
        store = SessionStore(files[name])
        store.init_meta(name, "agent", "", "", ["swe"])
        store.meta["name"] = f"Quarterly brief {minute}"
        if minute:
            store.meta["given"] = given_by("alex", "pearl")
        store.meta["last_active"] = f"2026-01-01T00:0{minute}:00+00:00"
        store.close(update_status=False)
    assert resolve_session(None, last=True, elsewhere=True) == files["chat"]
    # The one session left of several that are called so is taken without a question.
    assert resolve_session("Quarterly") == files["chat"]
    files.pop("chat").unlink()
    for query in ("Quarterly", "Quarterly brief 1", "pearl_a1234567", "pearl_"):
        assert resolve_session(query) is None and none_fits(query), query
    assert resolve_session(None, last=True) is None
    assert capsys.readouterr().out == ""


def test_words_said_in_a_session_find_it_when_no_name_does(saved, tmp_path, capsys):
    path = tmp_path / "cow.kohakutr"
    store = SessionStore(path)
    store.init_meta("cow", "agent", "", str(tmp_path), ["cat"])
    said = ("the retry of the lamp", "and the walrus?", "thanks")
    for text in said:
        store.append_event("cat", "user_input", {"content": text})
    store.close()
    assert resolve_session("walrus retry") == path
    assert "Reading what was said" in capsys.readouterr().err
    assert resolve_session("walrus bird") is None
    assert not capsys.readouterr().err, "each session is read once"
    assert resolve_session("dog") == saved[2]


def test_no_folder_and_no_answer_mean_no_session(saved, monkeypatch, tmp_path):
    def ended(prompt=""):
        raise EOFError

    monkeypatch.setattr("builtins.input", ended)
    assert resolve_session(None) is None and resolve_session("cat") is None
    monkeypatch.setenv("KT_SESSION_DIR", str(tmp_path / "none"))
    assert resolve_session("cat") is None


def test_a_converted_session_is_its_new_file_only(saved, tmp_path, monkeypatch, capsys):
    new = tmp_path / "cat_one.kohakutr-v4"
    fork = tmp_path / "cat_one-fork.kohakutr-v4"
    for age, path in ((8, fork), (9, new)):
        SessionStore(path).close()
        os.utime(path, (100 + age, 100 + age))
    assert resolve_session(None, last=True) == new
    assert resolve_session(str(saved[0])) == new, "the old path still finds it"
    assert resolve_session("cat_one.kohakutr") == new, "its own name, not the fork"
    assert resolve_session("fork") == fork
    _answers(monkeypatch, "2")
    assert resolve_session(None) == fork
    assert "2. cat_one-fork" in capsys.readouterr().out


def test_sessions_of_workers_are_listed_with_their_machine_where_they_are_wanted(
    monkeypatch, tmp_path, capsys
):
    monkeypatch.setenv("KT_SESSION_DIR", str(tmp_path))
    (tmp_path / "mirror").mkdir()
    team = [{"sid": "b_far", "on_node": "desk"}, {"sid": "a_near", "on_node": "_host"}]
    kept = {
        "a_near": {"cluster_members": team},
        "mirror/b_far": {"cluster_members": team, "on_node": "desk"},
        "mirror/c_alone": {"on_node": "bay"},
        # It was on a worker and goes on here since.
        "mirror/d_back": {"on_node": "_host", "former_nodes": ["bay"]},
    }
    files = {}
    for age, (name, meta) in enumerate(kept.items()):
        path = files[name] = tmp_path / f"{name}.kohakutr"
        store = SessionStore(path)
        store.init_meta(path.stem, "agent", "@pkg/creatures/tabby", "", ["cat"])
        for key, value in meta.items():
            store.meta[key] = value
        store.close()
        os.utime(path, (100 + age, 100 + age))
    _answers(monkeypatch, "2", "2")
    assert resolve_session(None, elsewhere=True) == files["mirror/c_alone"]
    back, alone, both = capsys.readouterr().out.splitlines()[1:4]
    assert "d_back" in back and " on " not in back
    assert "c_alone" in alone and alone.endswith("on bay")
    assert "a_near" in both and both.endswith("on desk")
    assert resolve_session("far", elsewhere=True) == files["mirror/b_far"]
    # A command that works on the file itself has only what is here.
    assert resolve_session(None) == files["a_near"]
    assert resolve_session("alone") is None
    # With no KT to reach the others, the part of a team that is here goes on alone.
    monkeypatch.setenv("KT_SERVER_URL", "http://127.0.0.1:1")
    capsys.readouterr()
    assert resume_there(row_of(files["mirror/b_far"])) is None
    assert "only the creatures on this computer" in capsys.readouterr().err
    assert resume_there(row_of(files["mirror/c_alone"])) == 1
    assert "kt resume c_alone --here" in capsys.readouterr().out
