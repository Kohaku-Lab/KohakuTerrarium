"""Unit tests for the remote half of :mod:`kohakuterrarium.api.ws.pty`."""

from types import SimpleNamespace

import pytest

from kohakuterrarium.api.ws import pty as pty_ws


class _Socket:
    def __init__(self):
        self.sent = []
        self.closed = False

    async def send_json(self, frame):
        self.sent.append(frame)

    async def close(self):
        self.closed = True


class _Service:
    host = "HOST"
    demux = "DEMUX"

    def __init__(self, *infos):
        self._infos = infos

    def connected_nodes(self):
        return ("w1",)

    async def list_creatures(self):
        return self._infos

    async def _resolve_home(self, creature_id):
        return "w1"


def _info(creature_id, name, graph_id):
    return SimpleNamespace(
        creature_id=creature_id, name=name, graph_id=graph_id, is_privileged=False
    )


@pytest.fixture
def proxied(monkeypatch):
    opened = []

    async def _accept(websocket):
        return None

    async def _proxy(**kw):
        opened.append((kw["target_node"], kw["namespace"], kw["body"]))

    monkeypatch.setattr(pty_ws, "accept_with_auth_echo", _accept)
    monkeypatch.setattr(pty_ws, "proxy_ws_to_lab", _proxy)
    return opened


@pytest.mark.parametrize("ref", ["alice_1", "alice"])
async def test_terminal_opens_for_the_sessions_creature(proxied, ref):
    service = _Service(_info("bob_1", "bob", "g2"), _info("alice_1", "alice", "g1"))
    await pty_ws.session_pty_ws(_Socket(), "g1", ref, service)
    assert proxied == [("w1", "terrarium.pty", {"creature_id": "alice_1"})]


@pytest.mark.parametrize("ref", ["bob_1", "bob"])
async def test_no_terminal_for_another_sessions_creature(proxied, ref):
    service = _Service(_info("bob_1", "bob", "g2"), _info("alice_1", "alice", "g1"))
    socket = _Socket()
    await pty_ws.session_pty_ws(socket, "g1", ref, service)
    assert proxied == []
    assert socket.sent == [{"type": "error", "data": f"creature {ref!r} not found"}]
    assert socket.closed
