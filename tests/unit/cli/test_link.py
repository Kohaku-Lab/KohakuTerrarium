"""``kt link``: the user's side of an invitation."""

import argparse
import sys

import httpx
import pytest

from kohakuterrarium import cli as fast
from kohakuterrarium.cli import link as link_mod
from kohakuterrarium.cli.parser.link import add_link_subparser
from kohakuterrarium.link import client


@pytest.fixture
def kt(monkeypatch, capsys):
    """Run ``kt link ...`` against scripted answers; returns code, output, requests."""
    asked = []
    answers = {
        ("GET", "sessions/active"): [{"session_id": "g1", "name": "ada"}],
        ("POST", "sessions/g1/guests/invitations"): {
            "code": "aa-bb",
            "text": "Join:\n\nkt-link join aa-bb --at X\n",
            "privileged": False,
        },
        ("GET", "sessions/g1/guests"): {
            "guests": [
                {
                    "guest_id": "guest_1",
                    "name": "claude",
                    "privileged": True,
                    "here": False,
                }
            ],
            "invitations": [{"guest_id": "guest_2"}],
        },
        ("DELETE", "sessions/g1/guests/guest_1"): {"removed": "guest_1"},
        ("POST", "symbionts/invitations"): {
            "code": "cc-dd",
            "text": "kt-link join cc-dd\n",
        },
        ("GET", "symbionts"): {
            "symbionts": [
                {"id": "guest_3", "name": "codex", "left": False, "here": False},
                {"id": "guest_4", "name": "old", "left": True, "here": False},
            ],
            "invitations": [],
        },
        ("DELETE", "symbionts/guest_3"): {"removed": "guest_3"},
    }

    def request(method, url, **kwargs):
        base, path = url.split("/api/")
        asked.append((method, base, path, kwargs.get("json"), kwargs["headers"]))
        answer = answers[(method, path)]
        if isinstance(answer, httpx.Response):
            return answer
        return httpx.Response(200, json=answer)

    monkeypatch.setattr(link_mod.httpx, "request", request)
    running = {"alive": True, "state": {"url": "http://0.0.0.0:8001"}}
    monkeypatch.setattr(link_mod, "_current_runtime", lambda: running)
    monkeypatch.delenv("KT_HOST_TOKEN", raising=False)

    def run(*words):
        parser = argparse.ArgumentParser()
        add_link_subparser(parser.add_subparsers())
        code = link_mod.link_cli(parser.parse_args(["link", *words]))
        said = capsys.readouterr()
        return code, said.out + said.err

    run.asked, run.answers, run.running = asked, answers, running
    return run


def test_the_text_for_the_agent_is_shown_as_the_server_wrote_it(kt):
    code, said = kt("invite")
    assert code == 0
    assert "\n\n  Join:\n\n  kt-link join aa-bb --at X\n" in said
    assert kt.asked[-1][:4] == (
        "POST",
        "http://127.0.0.1:8001",
        "sessions/g1/guests/invitations",
        {"privileged": False, "at": "http://127.0.0.1:8001", "chosen": False},
    )
    assert "on another machine: --at" in said


def test_an_address_for_another_machine(kt, monkeypatch):
    monkeypatch.setenv("KT_HOST_TOKEN", "secret")
    _code, said = kt("invite", "--privileged", "--at", "http://box:9/")
    assert "on another machine" not in said
    body = {"privileged": True, "at": "http://box:9/", "chosen": True}
    assert kt.asked[-1][3:] == (body, {"X-KT-Host-Token": "secret"})


def test_list_and_remove(kt):
    code, said = kt("list")
    assert (code, said) == (
        0,
        "claude  privileged  ada  away\ncodex  manages the whole KT  away\n"
        "Invitations not used yet: 1\n",
    )
    assert kt("remove", "@claude") == (0, "claude is removed.\n")
    assert kt.asked[-1][0] == "DELETE"
    code, said = kt("remove", "bob")
    assert code == 1 and "Invited: claude" in said
    assert kt("remove", "codex") == (0, "codex is removed.\n")


def test_one_name_in_two_places_is_asked_for(kt):
    kt.answers[("GET", "symbionts")]["symbionts"][0]["name"] = "claude"
    code, said = kt("remove", "claude")
    assert code == 1 and "  ada\n  --kt" in said
    assert kt.asked[-1][0] == "GET"
    assert kt("remove", "claude", "--session", "ada") == (0, "claude is removed.\n")
    assert kt.asked[-1][2] == "sessions/g1/guests/guest_1"


def test_which_session_is_asked_when_there_are_two(kt):
    rows = [{"session_id": "g1", "name": "ada"}, {"session_id": "g2", "name": "eve"}]
    kt.answers[("GET", "sessions/active")] = rows
    code, said = kt("invite")
    assert code == 1 and "g2  eve" in said
    assert kt("invite", "--session", "ada")[0] == 0
    kt.answers[("GET", "sessions/active")] = []
    assert kt("invite") == (1, "No session is open.\n")


def test_what_the_server_says_reaches_the_user(kt):
    refused = httpx.Response(401, json={"detail": {"error": "auth_required"}})
    kt.answers[("GET", "sessions/active")] = refused
    code, said = kt("invite")
    assert code == 1 and "asks for a login" in said
    kt.answers[("GET", "sessions/active")] = httpx.Response(500, text="oops")
    assert kt("invite") == (1, "the server answered 500\n")
    closed = {"code": "not_running", "message": "This session is not running."}
    refused = httpx.Response(404, json={"detail": closed})
    kt.answers[("GET", "sessions/active")] = refused
    assert kt("invite") == (1, "This session is not running.\n")
    kt.running["alive"] = False
    code, said = kt("invite")
    assert code == 1 and "kt serve" in said


def test_other_words_are_kt_link_itself(monkeypatch):
    calls = []
    monkeypatch.setattr(client, "main", lambda argv: calls.append(argv) or 0)
    monkeypatch.setattr(sys, "argv", ["kt", "link", "join", "aa-bb", "--name", "x"])
    assert fast.main() == 0
    assert calls == [["join", "aa-bb", "--name", "x"]]
    for word in ("invite", "--help"):
        monkeypatch.setattr(sys, "argv", ["kt", "link", word, "--help"])
        with pytest.raises(SystemExit):
            fast.main()
    assert len(calls) == 1


def test_the_whole_kt_needs_no_session(kt):
    kt.answers[("GET", "sessions/active")] = []
    code, said = kt("invite", "--kt")
    assert code == 0
    assert "  kt-link join cc-dd\n" in said and "manages the whole KT" in said
    assert kt("list", "--kt") == (0, "codex  manages the whole KT  away\n")
    assert kt("remove", "codex", "--kt") == (0, "codex is removed.\n")
    code, said = kt("remove", "old", "--kt")
    assert code == 1 and "Invited: codex" in said
    assert all(asked[2].startswith("symbionts") for asked in kt.asked)


def _programs(kt, session: str = "g1") -> None:
    """The server knows Claude Code, ready, and Codex, not signed in."""
    ready = {"name": "x", "detail": "", "usable": True, "installs": False}
    models = [{"id": "claude-code/opus", "name": "opus"}, {"id": "p/m", "name": "m"}]
    prepared = {"creature": "@a/b", "models": models, "model": "claude-code/opus"}
    away = {
        "title": {"text": "Not signed in"},
        "cause": {"text": "Codex needs your account."},
        "actions": [{"id": "sign_in"}],
    }
    kt.answers |= {
        ("GET", "programs"): [
            {**ready, "id": "claude-code", "name": "Claude Code"},
            {**ready, "id": "codex", "name": "Codex"},
        ],
        ("POST", "programs/claude-code/prepare"): prepared,
        ("POST", "programs/codex/prepare"): {"problem": {"detail": "", **away}},
        ("GET", f"sessions/active/{session}/creatures"): [{"name": "claude-code"}],
        ("POST", f"sessions/active/{session}/creatures"): {"creature_id": "c2"},
        ("POST", "sessions/active/creature"): {"session_id": "g9"},
    }


def test_a_program_is_added_to_the_open_session_under_a_free_name(kt):
    _programs(kt)
    code, said = kt("add", "claude", "--model", "m")
    assert code == 0 and "claude-code-2" in said
    method, _base, path, body, _headers = kt.asked[-1]
    assert (method, path) == ("POST", "sessions/active/g1/creatures")
    assert (body["config_path"], body["llm"]) == ("@a/b", "p/m")
    assert body["name"] == "claude-code-2"


def test_without_a_session_a_program_starts_one_in_this_folder(
    kt, tmp_path, monkeypatch
):
    _programs(kt)
    monkeypatch.chdir(tmp_path)
    kt.answers[("GET", "sessions/active")] = []
    code, said = kt("add", "claude")
    assert code == 0 and "kt attach g9" in said
    body = kt.asked[-1][3]
    assert (body["pwd"], body["llm"]) == (str(tmp_path), "claude-code/opus")


def test_what_is_missing_is_said_and_nothing_added(kt):
    _programs(kt)
    code, said = kt("add", "codex")
    assert code == 1 and "kt login codex" in said
    assert not [one for one in kt.asked if one[2].endswith("creatures")]


def test_without_a_terminal_the_three_ways_are_listed(kt):
    code, said = kt()
    assert code == 0 and not kt.asked
    for way in ("kt link add", "kt link invite", "kt link invite --kt"):
        assert way in said
