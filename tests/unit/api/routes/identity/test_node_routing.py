"""Unit tests for :mod:`kohakuterrarium.api.routes.identity.node_routing`."""

import inspect
import re
from pathlib import Path

import pytest
from fastapi import HTTPException

from kohakuterrarium.api.routes.identity import codex as codex_mod
from kohakuterrarium.api.routes.identity import grok as grok_mod
from kohakuterrarium.api.routes.identity.node_routing import (
    call_node_identity,
    is_host_target,
)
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
    / "utils"
    / "apiDeadlines.js"
)


def _frontend_ms(name: str) -> int:
    """The literal a frontend deadline constant is assigned."""
    source = FRONTEND_DEADLINES.read_text(encoding="utf-8")
    match = re.search(rf"^export const {name} = (\d+)$", source, re.MULTILINE)
    assert match, f"{name} is not a plain number in {FRONTEND_DEADLINES.name}"
    return int(match.group(1))


class _Host:
    def __init__(self, response=None, error=None):
        self.calls: list[dict] = []
        self._response = response if response is not None else {"ok": True}
        self._error = error

    async def request(self, **kwargs):
        self.calls.append(kwargs)
        if self._error is not None:
            raise self._error
        return self._response


class _Service:
    def __init__(self, host, nodes=("w1",)):
        self.host = host
        self._nodes = nodes

    def connected_nodes(self):
        return self._nodes


class TestIsHostTarget:
    def test_empty_and_host_ids_are_the_host(self):
        assert is_host_target(None)
        assert is_host_target("")
        assert is_host_target("_host")
        assert not is_host_target("w1")


class TestCallNodeIdentity:
    async def test_waits_the_lab_default_unless_told_otherwise(self):
        host = _Host({"keys": []})
        service = _Service(host)
        assert await call_node_identity(service, "w1", "list_keys") == {"keys": []}
        await call_node_identity(service, "w1", "codex_login", {"a": 1}, timeout=7.5)
        assert host.calls == [
            {
                "to_node": "w1",
                "namespace": "studio.identity",
                "type": "list_keys",
                "body": {},
                "timeout": DEFAULT_REQUEST_TIMEOUT_SECONDS,
            },
            {
                "to_node": "w1",
                "namespace": "studio.identity",
                "type": "codex_login",
                "body": {"a": 1},
                "timeout": 7.5,
            },
        ]

    async def test_unknown_node_is_404_without_a_request(self):
        host = _Host()
        with pytest.raises(HTTPException) as caught:
            await call_node_identity(_Service(host), "ghost", "list_keys")
        assert caught.value.status_code == 404
        assert host.calls == []

    async def test_transport_failure_is_502_naming_the_cause(self):
        host = _Host(error=TimeoutError("no response within 30.0s"))
        with pytest.raises(HTTPException) as caught:
            await call_node_identity(_Service(host), "w1", "list_keys")
        assert caught.value.status_code == 502
        assert "no response within 30.0s" in caught.value.detail

    @pytest.mark.parametrize(
        ("kind", "status"),
        [("not_found", 404), ("invalid", 400), ("unknown_type", 400), ("boom", 502)],
    )
    async def test_adapter_error_kinds_map_to_statuses(self, kind, status):
        host = _Host({"error": {"kind": kind, "message": "nope"}})
        with pytest.raises(HTTPException) as caught:
            await call_node_identity(_Service(host), "w1", "list_keys")
        assert caught.value.status_code == status
        assert caught.value.detail == "w1: nope"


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
        assert _frontend_ms("CODEX_LOGIN_TIMEOUT_MS") == (
            codex_mod.NODE_LOGIN_TIMEOUT_SECONDS * 1000
        )
        assert _frontend_ms("GROK_USAGE_TIMEOUT_MS") > (
            grok_mod.NODE_USAGE_TIMEOUT_SECONDS * 1000
        )
