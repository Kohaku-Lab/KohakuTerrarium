"""Unit tests for ``api/routes/own_node.py``; the process itself is not started."""

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from kohakuterrarium.api.deps import get_node
from kohakuterrarium.api.routes.own_node import router
from kohakuterrarium.machines.node.apart.keeper import STOPPED, NodeStatus
from kohakuterrarium.machines.node.apart.node import ApartNode
from kohakuterrarium.machines.node.apart.order import NodeOrder
from kohakuterrarium.machines.node.host import HostNode
from kohakuterrarium.terrarium import Terrarium


@pytest.fixture
def ask():
    app = FastAPI()
    app.include_router(router, prefix="/api/node")

    def of(node):
        app.dependency_overrides[get_node] = lambda: node
        return TestClient(app)

    return of


def test_creatures_in_the_server_have_no_process_to_start(ask, tmp_path):
    for node in (None, HostNode(Terrarium(), tmp_path)):
        client = ask(node)
        ready = {
            "separate": False,
            "state": "ready",
            "disk_full": False,
            "replaced": None,
        }
        assert client.get("/api/node").json() == ready
        assert client.post("/api/node/start").status_code == 409
        assert client.post("/api/node/restart").status_code == 409


def test_a_stopped_process_says_why_and_starts_again(ask, tmp_path, monkeypatch):
    node = ApartNode(tmp_path, NodeOrder(str(tmp_path)))
    left = (str(tmp_path / "walk.kohakutr"),)
    node.keeper._status = NodeStatus(
        STOPPED, since=12.4, crashes=3, exit_code=9, left_out=left, next_try=612.4
    )
    client = ask(node)
    assert client.get("/api/node").json() == {
        "separate": True,
        "state": "stopped",
        "since": 12,
        "crashes": 3,
        "exit_code": 9,
        "next_try": 612,
        "left_out": ["walk"],
        "hangs": False,
        "disk_full": False,
        "replaced": None,
    }
    started = []
    monkeypatch.setattr(node.keeper, "start", lambda: started.append(1))
    assert client.post("/api/node/start").json()["separate"] is True
    assert started == [1]
