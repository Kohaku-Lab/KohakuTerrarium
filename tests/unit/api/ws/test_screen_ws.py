"""The screen's socket through the real app: the right creature, frames as JSON."""

import base64
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from kohakuterrarium.api.auth.host_paths import require_unlimited
from kohakuterrarium.api.deps import get_service
from kohakuterrarium.api.ws import screen as module
from kohakuterrarium.terrarium.service.node.stream import NodeStream


class Stream(NodeStream):
    setup = {"place": "desk.one", "places": ["desk.one"]}

    def __init__(self):
        self.frames = [{"type": "state", "running": True}, {"type": "frame"}]
        self.frames[1]["jpeg"] = b"\xff\xd8jpeg"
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
    def __init__(self):
        self.opened = []

    async def list_creatures(self):
        return [
            SimpleNamespace(
                creature_id="alice_1", name="alice", graph_id="g1", is_privileged=True
            )
        ]

    async def node_stream(self, name, args, *, creature):
        self.opened.append((name, args, creature))
        return Stream()


@pytest.fixture
def service():
    return Service()


@pytest.fixture
def app(service):
    app = FastAPI()
    app.include_router(module.router)
    app.dependency_overrides[get_service] = lambda: service
    app.dependency_overrides[require_unlimited] = lambda: None
    return app


def test_frames_of_the_sessions_creature_arrive_as_json(app, service):
    url = "/ws/sessions/g1/creatures/alice/screen?place=desk.one"
    with TestClient(app).websocket_connect(url) as socket:
        assert socket.receive_json() == {"type": "places", **Stream.setup}
        assert socket.receive_json() == {"type": "state", "running": True}
        frame = socket.receive_json()
        assert base64.b64decode(frame["jpeg"]) == b"\xff\xd8jpeg"
    assert service.opened == [
        ("attach.screen", {"creature_id": "alice_1", "place": "desk.one"}, "alice_1")
    ]


def test_another_sessions_creature_is_not_shown(app, service):
    url = "/ws/sessions/g2/creatures/alice/screen"
    with TestClient(app).websocket_connect(url) as socket:
        assert "not found" in socket.receive_json()["data"]
    assert service.opened == []


def test_the_route_asks_for_an_account_without_limits():
    (route,) = module.router.routes
    assert [needed.dependency for needed in route.dependencies] == [require_unlimited]
