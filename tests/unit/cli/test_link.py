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
        {"privileged": False, "at": "http://127.0.0.1:8001"},
    )
    assert "on another machine: --at" in said


def test_an_address_for_another_machine(kt, monkeypatch):
    monkeypatch.setenv("KT_HOST_TOKEN", "secret")
    _code, said = kt("invite", "--privileged", "--at", "http://box:9/")
    assert "on another machine" not in said
    body = {"privileged": True, "at": "http://box:9/"}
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
