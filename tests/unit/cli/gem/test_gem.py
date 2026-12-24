"""``cli/gem/gem.py``: what each command asks the server, and what it says."""

import json

from kohakuterrarium.cli.gem import gem as gem_module
from kohakuterrarium.studio.gems.record.settings import GemSettings

from tests.unit.cli.gem.conftest import run as _run

ROW = {
    "id": "ruby",
    "name": "Ruby",
    "state": "waiting",
    "next_wake": {"at": 1.8e9, "reason": "evening", "item": ""},
    "open_entries": 2,
    "unopened_results": 1,
    "error": "",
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
    assert capsys.readouterr().err.strip() == "no Gem"
    assert asked[-1][1] == "/api/gems/%E7%90%A5%E7%8F%80%2Fx"
    answers["/api/gems"] = (200, [])
    assert _run("--json", "list") == 0
    assert json.loads(capsys.readouterr().out) == []


def test_without_a_folder_it_is_said_to_see_the_whole_kt(server, capsys, tmp_path):
    asked, answers = server
    answers["/api/gems"] = (200, WHOLE)
    assert _run("new", "Ruby") == 0
    assert not asked[-1][2].get("looks_after")
    answers["/api/gems/ruby"] = (200, WHOLE)
    assert _run("show", "ruby") == 0
    assert "looks_after: (the whole KT alike)" in capsys.readouterr().out
    named = {**WHOLE, "looks_after": [str(tmp_path)]}
    answers["/api/gems/ruby"] = (200, named)
    assert _run("show", "ruby") == 0
    out = capsys.readouterr().out
    assert f"looks_after: {tmp_path}" in out and "whole KT" not in out


def test_a_new_gem_without_a_model_is_not_called_ready(server, capsys, monkeypatch):
    _, answers = server
    answers["/api/gems"] = (200, WHOLE)
    monkeypatch.setattr(gem_module, "usable_model", lambda: "")
    assert _run("new", "Ruby") == 0
    assert "kt setup" in capsys.readouterr().out
    monkeypatch.setattr(gem_module, "usable_model", lambda: "own/small")
    assert _run("new", "Ruby") == 0
    out = capsys.readouterr().out
    assert "kt setup" not in out and "kt gem connect Ruby" in out


def test_new_set_and_work(server, capsys, tmp_path, monkeypatch):
    asked, answers = server
    monkeypatch.chdir(tmp_path)
    answers["/api/gems"] = (200, WHOLE)
    answers["/api/gems/ruby"] = (200, WHOLE)
    answers["/api/gems/options"] = (200, {"defaults": GemSettings().to_dict()})
    assert _run("new", "Ruby", "--for", "tidy", "--folder", ".") == 0
    assert asked[-1][2] == {
        "name": "Ruby",
        "purpose": "tidy",
        "looks_after": [str(tmp_path)],
    }
    words = ("purpose=a=b", "slots=09:00, 18:00", "steady_minutes=30", "rhythm=patrol")
    words += ("app_notices=off",)
    assert _run("set", "ruby", *words) == 0
    assert asked[-1][2] == {
        "purpose": "a=b",
        "settings": {
            "slots": ["09:00", "18:00"],
            "steady_minutes": 30,
            "rhythm": "patrol",
            "app_notices": False,
        },
    }
    for wrong in ("nothing", "colour=red", "steady_minutes=often", "app_notices=2"):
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
        "reasons": ["evening"],
        "outcome": "failed",
        "error": "no model",
        "did": [{"do": "started", "title": "Tests"}],
        "said": "",
    }
    answers["/api/gems/ruby/diary"] = (200, {"entries": [entry], "more": False})
    answers["/api/gems/ruby/rest"] = (200, ROW)
    answers["/api/gems/ruby/open"] = (200, {"session_id": "s1"})
    answers["/api/gems/ruby"] = (200, {"status": "removed"})
    assert _run("diary", "ruby", "-n", "3") == 0
    out = capsys.readouterr().out
    assert "evening\n  failed: no model\n  - started Tests" in out
    assert asked[-1][1].endswith("/diary?limit=3")
    assert _run("rest", "ruby", "--end") == 0 and asked[-1][2] == {"end": True}
    assert _run("remove", "ruby") == 0 and asked[-1][0] == "DELETE"
    attached = []
    monkeypatch.setattr(
        gem_module, "attach_cli", lambda *args: attached.append(args) or 0
    )
    assert _run("open", "ruby") == 0 and attached == [("s1", "http://kt")]
