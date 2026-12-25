"""The part of ``kt doctor`` that lists what is open."""

import httpx
import pytest

import kohakuterrarium.cli.doctor.open_things as open_things
from kohakuterrarium.api.auth.config import AuthConfig
from kohakuterrarium.studio.setup import approvals

REACH = {
    "id": "reach.no_login",
    "level": "others",
    "title": "Open to others",
    "meaning": "Anyone can.",
    "items": [],
    "node": "",
}
FREE = {
    "id": "creatures.free",
    "level": "owner",
    "title": "Free",
    "meaning": "No question.",
    "items": [{"label": "alice"}, {"label": "bash", "detail": "bob"}],
    "node": "w1",
}


@pytest.fixture
def servers(monkeypatch):
    """Answers by port; an exception stands for a server that cannot be read."""
    answers, asked = {}, []

    def get(url, headers, **_):
        asked.append((url, headers))
        answer = answers[int(url.split(":")[2].split("/")[0])]
        if isinstance(answer, Exception):
            raise answer
        status, body = answer
        return httpx.Response(status, json=body, request=httpx.Request("GET", url))

    monkeypatch.setattr(open_things, "ports", lambda: tuple(answers))
    monkeypatch.setattr(open_things.httpx, "get", get)
    config = AuthConfig(host_token="h", admin_token="a")
    monkeypatch.setattr(open_things, "load_auth_config", lambda: config)
    return answers, asked


def test_without_a_server_it_looks_at_this_machine(servers):
    approvals.choose(True)
    assert open_things.open_things_lines() == ["What is open: nothing"]
    approvals.choose(False)
    lines = open_things.open_things_lines()
    assert lines[0] == "What is open: 1" and "do not ask" in lines[1]


def test_running_servers_answer_once_and_others_come_first(servers):
    answers, asked = servers
    answers[8001] = (200, {"findings": [FREE, REACH], "silent": ["w2"]})
    answers[8002] = (200, {"findings": [FREE], "silent": []})
    assert open_things.open_things_lines() == [
        "What is open: 2",
        " ! Open to others",
        "     Anyone can.",
        " · Free (w1)",
        "     No question.",
        "     - alice",
        "     - bash: bob",
        " ? No answer from the machine w2.",
    ]
    assert asked[0][0] == "http://127.0.0.1:8001/api/audit"
    assert asked[0][1] == {"Authorization": "Bearer h", "X-Admin-Token": "a"}


@pytest.mark.parametrize("answer", [(401, {}), (200, []), httpx.ConnectError("gone")])
def test_a_server_that_does_not_answer_is_named(servers, answer):
    approvals.choose(True)
    servers[0][8001] = answer
    first, note = open_things.open_things_lines()
    assert first == "What is open: not known" and "port 8001" in note
