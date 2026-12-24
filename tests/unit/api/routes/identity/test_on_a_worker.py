"""Keys and logins of a worker, asked of the host."""

import inspect
import json
import re
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from kohakuterrarium.api.deps import get_service
from kohakuterrarium.api.routes.identity import api_keys, codex, grok, mcp
from kohakuterrarium.api.routes.identity.node_routing import call_node_identity
from kohakuterrarium.laboratory._internal.client import ClientConnector
from kohakuterrarium.laboratory._internal.host import HostEngine
from kohakuterrarium.laboratory.config import DEFAULT_REQUEST_TIMEOUT_SECONDS
from kohakuterrarium.studio.deploy import deploy_creature_to_node
from kohakuterrarium.terrarium.service.remote import RemoteTerrariumService

FRONTEND_DEADLINES = (
    Path(__file__).resolve().parents[5]
    / "src"
    / "kohakuterrarium-frontend"
    / "src"
    / "platform"
    / "api"
    / "apiDeadlines.js"
)


def _frontend_ms(name: str) -> int:
    """The literal a frontend deadline constant is assigned."""
    source = FRONTEND_DEADLINES.read_text(encoding="utf-8")
    match = re.search(rf"^export const {name} = (\d+)$", source, re.MULTILINE)
    assert match, f"{name} is not a plain number in {FRONTEND_DEADLINES.name}"
    return int(match.group(1))


class _Lab:
    """A laboratory with the worker ``w1``, which answers with ``response``."""

    def __init__(self, response=None, error=None):
        self.asked = []
        self.host = self
        self._response = response if response is not None else {}
        self._error = error

    def connected_nodes(self):
        return ("w1",)

    async def request(self, **kwargs):
        self.asked.append((kwargs["to_node"], kwargs["type"], kwargs["body"]))
        if self._error is not None:
            raise self._error
        return self._response


def _client(lab: _Lab) -> TestClient:
    app = FastAPI()
    for module in (api_keys, codex, grok, mcp):
        app.include_router(module.router)
    app.dependency_overrides[get_service] = lambda: lab
    return TestClient(app)


KEY = {"provider": "openai", "key": "sk-1"}
SERVER = {"name": "fs", "command": "npx"}
ROW = {"name": "fs", "command": "uvx"}
CHANGE = {"name": "fs", "changes": {"command": "npx"}, "based_on": ROW}


@pytest.mark.parametrize(
    "method, url, body, asked",
    [
        ("GET", "/keys", None, ("list_keys", {})),
        ("POST", "/keys", KEY, ("save_key", KEY)),
        ("DELETE", "/keys/openai", None, ("remove_key", {"provider": "openai"})),
        ("POST", "/codex-login", None, ("codex_login", {})),
        ("GET", "/codex-status", None, ("codex_status", {})),
        ("GET", "/codex-usage", None, ("codex_usage", {})),
        (
            "POST",
            "/codex-reset-consume",
            {"idempotency_key": "k"},
            ("codex_reset_consume", {"idempotency_key": "k", "credit_id": ""}),
        ),
        ("GET", "/grok-status", None, ("grok_status", {})),
        ("GET", "/grok-usage", None, ("grok_usage", {})),
        ("GET", "/mcp", None, ("list_mcp_servers", {})),
        ("DELETE", "/mcp/fs", None, ("remove_mcp_server", {"name": "fs"})),
        (
            "PATCH",
            "/mcp/fs",
            {"command": "npx", "based_on": ROW},
            ("change_mcp_server", CHANGE),
        ),
    ],
)
def test_the_logins_of_a_worker_are_its_own(method, url, body, asked):
    """Nothing is read or changed on the host in place of it."""
    lab = _Lab({"providers": [], "servers": []})
    answer = _client(lab).request(method, url, params={"node": "w1"}, json=body)
    assert answer.status_code == 200, answer.text
    assert lab.asked == [("w1", *asked)]
    ghost = _client(lab).request(method, url, params={"node": "ghost"}, json=body)
    assert ghost.status_code == 404 and len(lab.asked) == 1


def test_signing_in_on_a_worker_shows_its_code():
    """Also when the page asked for the way of this computer."""
    lab = _Lab({"url": "https://x/device", "code": "AB-12", "seconds": 900})
    url = "/codex-login-stream?way=browser&node="
    lines = _client(lab).post(url + "w1").text.splitlines()
    first, last = map(json.loads, lines)
    assert (first["event"], first["user_code"]) == ("device_code", "AB-12")
    assert last["event"] == "completed"
    assert [one[1] for one in lab.asked] == ["codex_login_code", "codex_login_wait"]
    [away] = map(json.loads, _client(lab).post(url + "w2").text.splitlines())
    assert away["event"] == "error" and "w2" in away["message"]


@pytest.mark.parametrize(
    "lab, status, words",
    [
        (_Lab(error=TimeoutError("no answer within 30 s")), 502, "within 30 s"),
        (_Lab({"error": {"kind": "not_found", "message": "nope"}}), 404, "w1: nope"),
        (_Lab({"error": {"kind": "invalid", "message": "nope"}}), 400, "w1: nope"),
        (_Lab({"error": {"kind": "changed", "message": "nope"}}), 409, "w1: nope"),
        (_Lab({"error": {"kind": "boom", "message": "nope"}}), 502, "w1: nope"),
    ],
)
def test_a_worker_that_does_not_do_it_says_why(lab, status, words):
    answer = _client(lab).get("/keys", params={"node": "w1"})
    assert answer.status_code == status and words in answer.json()["detail"]


class TestLabRequestTimeoutIsShared:
    def test_every_host_to_worker_default_is_the_one_constant(self):
        defaults = {
            "Host.request": inspect.signature(HostEngine.request).parameters["timeout"],
            "Client.request": inspect.signature(ClientConnector.request).parameters[
                "timeout"
            ],
            "call_node_identity": inspect.signature(call_node_identity).parameters[
                "timeout"
            ],
            "deploy_creature_to_node": inspect.signature(
                deploy_creature_to_node
            ).parameters["timeout"],
            "RemoteTerrariumService": inspect.signature(
                RemoteTerrariumService.__init__
            ).parameters["request_timeout"],
        }
        assert {
            name: param.default for name, param in defaults.items()
        } == dict.fromkeys(defaults, DEFAULT_REQUEST_TIMEOUT_SECONDS)

    def test_frontend_mirror_matches_and_its_margin_outlasts_the_host(self):
        assert _frontend_ms("LAB_REQUEST_TIMEOUT_MS") == (
            DEFAULT_REQUEST_TIMEOUT_SECONDS * 1000
        )
        assert _frontend_ms("SERVER_BOUND_MARGIN_MS") >= 5000

    def test_frontend_outlasts_the_longer_identity_waits(self):
        assert _frontend_ms("GROK_USAGE_TIMEOUT_MS") > (
            grok.NODE_USAGE_TIMEOUT_SECONDS * 1000
        )
