"""The sockets of a screen and a terminal: the right creature, pictures as bytes."""

from types import SimpleNamespace

import pytest
from fastapi import FastAPI, HTTPException, WebSocketDisconnect
from fastapi.testclient import TestClient

from kohakuterrarium.api.auth.config import AuthConfig
from kohakuterrarium.api.auth.host_paths import require_unlimited
from kohakuterrarium.api.deps import get_service
from kohakuterrarium.api.ws import pty, screen
from kohakuterrarium.terrarium.service.node.stream import NodeStream


class Stream(NodeStream):
    setup = {"place": "desk.one", "places": ["desk.one"]}

    def __init__(self):
        self.frames = [{"type": "state", "running": True}, {"type": "frame"}]
        self.frames[1]["jpeg"] = b"\xff\xd8jpeg"
        self.frames.append({"type": "sound", "pcm": b"\1\0\2\0"})
        self.got = []

    async def __anext__(self):
        if not self.frames:
            raise StopAsyncIteration
        return self.frames.pop(0)

    async def send(self, frame):
        self.got.append(frame)

    async def aclose(self):
        pass


class Service:
    node_id = "_host"

    def __init__(self):
        self.opened = []

    async def list_creatures(self):
        return [
            SimpleNamespace(
                creature_id="alice_1", name="alice", graph_id="g1", is_privileged=True
            )
        ]

    async def node_stream(self, name, args, *, creature="", node=""):
        self.opened.append((name, args, creature))
        return Stream()


@pytest.fixture
def service():
    return Service()


@pytest.fixture
def app(service):
    app = FastAPI()
    app.include_router(screen.router)
    app.include_router(pty.router)
    app.dependency_overrides[get_service] = lambda: service
    app.dependency_overrides[require_unlimited] = lambda: None
    return app


def test_the_state_and_the_pictures_of_the_sessions_creature_arrive(app, service):
    url = "/ws/sessions/g1/creatures/alice/screen?place=desk.one"
    with TestClient(app).websocket_connect(url) as socket:
        assert socket.receive_json() == {"type": "places", **Stream.setup}
        assert socket.receive_json() == {"type": "state", "running": True}
        assert socket.receive_bytes() == b"\xff\xd8jpeg"
        assert socket.receive_bytes() == b"KTs\0\1\0\2\0"
    assert service.opened == [
        ("attach.screen", {"creature_id": "alice_1", "place": "desk.one"}, "alice_1")
    ]


@pytest.mark.parametrize("what", ["screen", "pty"])
def test_another_sessions_creature_is_not_shown(app, service, what):
    url = f"/ws/sessions/g2/creatures/alice/{what}"
    with TestClient(app).websocket_connect(url) as socket:
        assert "not found" in socket.receive_json()["data"]
    assert service.opened == []


def test_a_limited_account_gets_no_screen(app, service):
    def limited():
        raise HTTPException(403)

    app.dependency_overrides[require_unlimited] = limited
    url = "/ws/sessions/g1/creatures/alice/screen"
    with pytest.raises(WebSocketDisconnect):
        with TestClient(app).websocket_connect(url) as socket:
            socket.receive_json()
    assert service.opened == []


def test_only_who_may_change_the_settings_signs_in_for_the_creatures(app, service):
    app.state.auth_config = AuthConfig(admin_token="secret")
    url, client = "/ws/settings/browser/sign-in", TestClient(app)
    for headers in ({}, {"X-Admin-Token": "secre"}):
        with pytest.raises(WebSocketDisconnect):
            with client.websocket_connect(url, headers=headers) as socket:
                socket.receive_json()
    assert service.opened == []
    with client.websocket_connect(url, headers={"X-Admin-Token": "secret"}) as socket:
        assert socket.receive_json() == {"type": "places", **Stream.setup}
    assert [name for name, *_ in service.opened] == ["attach.sign_in"]
