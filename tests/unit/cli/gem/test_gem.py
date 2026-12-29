"""``cli/gem/gem.py``: what each command asks the server, and what it says."""

import json
import sys

import pytest

from kohakuterrarium.cli import main
from kohakuterrarium.cli.gem import gem as gem_module
from kohakuterrarium.hosting.at_login.server import ServerStart
from kohakuterrarium.studio.gems.record import refusals
from kohakuterrarium.studio.gems.record.settings import GemSettings
from kohakuterrarium.utils.config_dir import config_path
from kohakuterrarium.utils.wording.language import LANGUAGES, prefer
from tests.helpers.system.login_starts import use_system

from tests.unit.cli.gem.conftest import run as _run

ROW = {
    "id": "ruby",
    "name": "Ruby",
    "state": "waiting",
    "next_wake": {
        "at": 1.8e9,
        "reason": "evening",
        "why": {"kind": "evening", "text": ""},
    },
    "open_entries": 2,
    "unopened_results": 1,
    "error": "",
    "trouble": None,
}
WHOLE = {
    **ROW,
    "purpose": "",
    "creature": "",
    "model": "",
    "looks_after": [],
    "settings": {"rhythm": "day"},
}


def test_list_and_errors(server, capsys):
    asked, answers = server
    answers["/api/gems"] = (200, [ROW, {**ROW, "name": "Opal", "next_wake": None}])
    assert _run() == 0
    out = capsys.readouterr().out
    assert "Ruby: waiting, wakes" in out and "2 open, 1 unread" in out
    assert "Opal: lives in another KT" in out
    assert _run("show", "琥珀/x") == 1
    assert capsys.readouterr().err.strip() == "no Gems"
    assert asked[-1][1] == "/api/gems/%E7%90%A5%E7%8F%80%2Fx"
    answers["/api/gems"] = (200, [])
    assert _run("--json", "list") == 0
    assert json.loads(capsys.readouterr().out) == []


@pytest.mark.parametrize("command", ["gems", "gem"])
def test_the_former_name_of_the_command_still_works(
    server, monkeypatch, capsys, command
):
    server[1]["/api/gems"] = (200, [ROW])
    monkeypatch.setattr(sys, "argv", ["kt", command, "list"])
    assert main() == 0
    assert "Ruby: waiting" in capsys.readouterr().out


def test_without_a_folder_it_is_said_to_see_the_whole_kt(server, capsys, tmp_path):
    asked, answers = server
    answers["/api/gems"] = (200, WHOLE)
    assert _run("new", "Ruby") == 0
    assert asked[-2][0] == "POST" and not asked[-2][2].get("looks_after")
    answers["/api/gems/ruby"] = (200, WHOLE)
    assert _run("show", "ruby") == 0
    assert "looks_after=(the whole KT alike)" in capsys.readouterr().out
    named = {**WHOLE, "looks_after": [str(tmp_path)]}
    answers["/api/gems/ruby"] = (200, named)
    assert _run("show", "ruby") == 0
    out = capsys.readouterr().out
    assert f"looks_after={tmp_path}" in out and "whole KT" not in out


def test_a_new_gem_without_a_model_is_not_called_ready(server, capsys, monkeypatch):
    _, answers = server
    answers["/api/gems"] = (200, WHOLE)
    monkeypatch.setattr(gem_module, "usable_model", lambda: "")
    assert _run("new", "Ruby") == 0
    assert "kt setup" in capsys.readouterr().out
    monkeypatch.setattr(gem_module, "usable_model", lambda: "own/small")
    assert _run("new", "Ruby") == 0
    out = capsys.readouterr().out
    assert "kt setup" not in out and "kt gems connect Ruby" in out


def test_a_gem_without_a_name_gets_one_that_is_free(server):
    asked, answers = server
    taken = [{**ROW, "name": name.lower()} for name in gem_module.NAMES]
    for there, named in (([], "Opal"), (taken[:1], "Jade"), (taken, "Opal 2")):
        answered = iter([there, WHOLE])
        answers["/api/gems"] = lambda: (200, next(answered))  # noqa: B023
        assert _run("new", "--for", "tidy") == 0
        assert asked[-2][2]["name"] == named


def test_a_wake_is_said_to_begin_and_not_what_the_last_one_missed(
    server, capsys, monkeypatch
):
    _, answers = server
    row = {**WHOLE, "error": "This ...", "trouble": {"kind": "model", "text": ""}}
    answers["/api/gems/ruby/wake"] = (200, row)
    monkeypatch.setattr(gem_module, "usable_model", lambda: "own/small")
    assert _run("wake", "ruby") == 0
    out = capsys.readouterr().out
    assert "waking up" in out and "kt gems diary Ruby" in out and "kt setup" not in out
    monkeypatch.setattr(gem_module, "usable_model", lambda: "")
    assert _run("wake", "ruby") == 0
    out = capsys.readouterr().out
    assert "kt setup" in out and "waking up" not in out


def test_a_wake_that_failed_for_want_of_a_model_names_the_way_out(server, capsys):
    _, answers = server
    row = {**ROW, "error": "This ...", "trouble": {"kind": "model", "text": ""}}
    answers["/api/gems"] = (200, [row])
    assert _run() == 0
    out = capsys.readouterr().out
    assert "kt setup" in out and "kt gems wake Ruby" in out and "This ..." not in out


REFUSED = [
    refusals.NO_GEM.format(name="Opal"),
    refusals.TAKEN.format(name="Opal"),
    refusals.TAKEN_BY_OTHERS.format(name="Opal"),
    refusals.NEEDS_NAME.format(most=40),
    refusals.ELSEWHERE,
]


@pytest.mark.parametrize("language", [*LANGUAGES[1:]])
def test_a_first_user_reads_their_own_language(server, capsys, monkeypatch, language):
    """Every sentence is said by its English key: one that differs would raise."""
    _, answers = server
    monkeypatch.setattr(gem_module, "usable_model", lambda: "")
    prefer(language)
    try:
        rows = [{**ROW, "state": s} for s in ("working", "resting", "waiting")]
        answers["/api/gems"] = (200, [*rows, {**ROW, "next_wake": None}])
        assert _run() == 0
        for reason in REFUSED:
            answers["/api/gems/opal"] = (404, {"detail": reason})
            assert _run("show", "opal") == 1
        listed = capsys.readouterr()
        answers["/api/gems"] = (200, WHOLE)
        assert _run("new", "Ruby") == 0
        answers["/api/gems"] = (200, [])
        assert _run() == 0
    finally:
        prefer(None)
    said = listed.out + capsys.readouterr().out
    for english in ("wakes", "waiting", "unread", "Talk", "No Gems yet", "restart"):
        assert english not in said
    assert not any(reason in listed.err for reason in REFUSED)
    assert "Opal" in listed.err and "kt gems open Ruby" in said


def test_a_new_gem_tells_how_kt_comes_back_after_a_restart(server, capsys, monkeypatch):
    use_system(monkeypatch, "win32")
    _, answers = server
    answers["/api/gems"] = (200, WHOLE)
    assert _run("new", "Ruby") == 0
    assert "kt serve at-login on" in capsys.readouterr().out
    ServerStart(config_path()).on([], {})
    assert _run("new", "Ruby") == 0
    out = capsys.readouterr().out
    assert "starts by itself" in out and "kt serve" not in out


def test_new_set_and_work(server, capsys, tmp_path, monkeypatch):
    asked, answers = server
    monkeypatch.chdir(tmp_path)
    answers["/api/gems"] = (200, WHOLE)
    answers["/api/gems/ruby"] = (200, WHOLE)
    answers["/api/gems/options"] = (200, {"defaults": GemSettings().to_dict()})
    assert _run("new", "Ruby", "--for", "tidy", "--folder", ".") == 0
    # A server from before it knew what a month uses is asked, and lives without it.
    assert (asked[-1][0], asked[-2][0]) == ("GET", "POST")
    assert asked[-2][2] == {
        "name": "Ruby",
        "purpose": "tidy",
        "looks_after": [str(tmp_path)],
        "settings": {"remembers": True},
    }
    assert _run("new", "Jade", "--no-remember") == 0
    assert asked[-2][2]["settings"] == {"remembers": False}
    capsys.readouterr()
    one = {"tokens": 1_600_000, "usd": "0.08"}
    month = {"measured": True, "rhythms": {"day": one}}
    answers["/api/gems/options/month"] = (200, month)
    assert _run("show", "ruby") == 0
    assert "1.6M tokens and $0.08 a month" in capsys.readouterr().out
    assert asked[-1][1] == "/api/gems/options/month?model=&gem=ruby"
    words = ("purpose=a=b", "slots=09:00, 18:00", "steady_minutes=30", "rhythm=patrol")
    words += ("app_notices=off", "look=jade")
    assert _run("set", "ruby", *words) == 0
    assert asked[-1][2] == {
        "purpose": "a=b",
        "look": "jade",
        "settings": {
            "slots": ["09:00", "18:00"],
            "steady_minutes": 30,
            "rhythm": "patrol",
            "app_notices": False,
        },
    }
    assert _run("set", "ruby", "wakes_on=when charging; when tag desk") == 0
    rules = [{"what": "charging"}, {"what": "tag", "which": "desk"}]
    assert asked[-1][2]["settings"] == {"wakes_on": rules}
    for wrong in ("nothing", "colour=red", "steady_minutes=often", "app_notices=2") + (
        "wakes_on=charging",
        "steady_minutes=nan",
        "slots=inf",
    ):
        assert _run("set", "ruby", wrong) == 1
    assert "colour" in capsys.readouterr().err

    item = {
        "id": "g1",
        "state": "open",
        "what": "mail",
        "wake_text": "daily 08:30",
        "note": "",
    }
    answers["/api/gems/ruby/work"] = (200, item)
    assert _run("work", "ruby", "read", "mail", "--wake", "daily 08:30") == 0
    assert asked[-1][2] == {"what": "read mail", "wake": "daily 08:30"}
    answers["/api/gems/ruby/work"] = (200, [item, {**item, "state": "done"}])
    capsys.readouterr()
    assert _run("work", "ruby") == 0
    assert capsys.readouterr().out == "g1 open: mail  [daily 08:30]\n"


def test_diary_rest_remove_and_open(server, capsys, monkeypatch):
    asked, answers = server
    entry = {
        "started": 1.8e9,
        "why": [{"kind": "evening", "text": ""}, {"kind": "asked", "text": ""}],
        "trouble": {"kind": "cut", "text": ""},
        "did": [{"do": "started", "title": "Tests"}],
        "said": "",
    }
    answers["/api/gems/ruby/diary"] = (200, {"entries": [entry], "more": False})
    answers["/api/gems/ruby/rest"] = (200, ROW)
    answers["/api/gems/ruby/open"] = (200, {"session_id": "s1"})
    answers["/api/gems/ruby"] = (200, {"status": "removed"})
    assert _run("diary", "ruby", "-n", "3") == 0
    out = capsys.readouterr().out
    assert "Evening · You woke it\n  not finished: KT stopped" in out
    assert "\n  - started Tests" in out
    assert asked[-1][1].endswith("/diary?limit=3")
    assert _run("rest", "ruby", "--end") == 0 and asked[-1][2] == {"end": True}
    assert _run("remove", "ruby") == 0 and asked[-1][0] == "DELETE"
    attached = []
    monkeypatch.setattr(
        gem_module, "attach_cli", lambda *args: attached.append(args) or 0
    )
    assert _run("open", "ruby") == 0 and attached == [("s1", "http://kt")]
