"""``/api/node`` of a server that runs its creatures itself."""

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from kohakuterrarium.api.deps import get_node
from kohakuterrarium.api.routes.own_node import router
from kohakuterrarium.machines.node.host import HostNode
from kohakuterrarium.terrarium import Terrarium


@pytest.mark.parametrize(
    "there, changes", [(False, ("start", "restart")), (True, ("start",))]
)
def test_creatures_in_the_server_have_no_process_to_start(tmp_path, there, changes):
    node = HostNode(Terrarium(), tmp_path) if there else None
    app = FastAPI()
    app.include_router(router, prefix="/api/node")
    app.dependency_overrides[get_node] = lambda: node
    client = TestClient(app)
    told = client.get("/api/node").json()
    assert (told["separate"], told["state"]) == (False, "ready")
    for change in changes:
        assert client.post(f"/api/node/{change}").status_code == 409
