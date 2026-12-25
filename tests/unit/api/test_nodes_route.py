"""``/api/nodes``: the machines of a host, one that is lost, and a creature sent to one."""

import asyncio

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from kohakuterrarium.api.deps import get_service
from kohakuterrarium.api.routes.machines import nodes as nodes_mod
from kohakuterrarium.studio.deploy import DeployError


class _Machine:
    """A machine with ``creatures`` creatures; ``None`` when it does not answer."""

    def __init__(self, creatures, together=None):
        self.creatures, self.together = creatures, together

    async def list_creatures(self):
        if self.together is not None:
            await asyncio.wait_for(self.together.wait(), 10)
        if self.creatures is None:
            raise RuntimeError("dead")
        return [object()] * self.creatures

    async def status_snapshot(self):
        return {}


class _Host:
    node_id, host = "_host", None

    def __init__(self, **machines):
        self.machines = {"_host": _Machine(1), **machines}

    def connected_nodes(self):
        return tuple(node for node in self.machines if node != "_host")

    def service_for(self, node_id):
        return self.machines[node_id]


def _client(service):
    app = FastAPI()
    app.state.lab_mode = "lab-host"
    app.dependency_overrides[get_service] = lambda: service
    app.include_router(nodes_mod.router, prefix="/nodes")
    return TestClient(app)


def test_all_machines_are_asked_at_once_and_a_lost_one_stays_in_the_list():
    together = asyncio.Barrier(3)
    host = _Host(w1=_Machine(2, together), w2=_Machine(None, together))
    host.machines["_host"].together = together
    client = _client(host)
    rows = client.get("/nodes").json()["nodes"]
    assert [(row["node_id"], row["status"], row["creatures"]) for row in rows] == [
        ("_host", "online", 1),
        ("w1", "online", 2),
        ("w2", "unreachable", None),
    ]


def test_the_state_of_one_machine():
    client = _client(_Host(w1=_Machine(2), w2=_Machine(None)))
    found = client.get("/nodes/w1/status").json()
    assert (found["ok"], found["creatures"], found["drive"]) == (True, 2, None)
    lost = client.get("/nodes/w2/status")
    assert lost.status_code == 503 and "dead" in lost.json()["detail"]
    assert client.get("/nodes/ghost/status").status_code == 404


@pytest.mark.parametrize(
    "node, outcome, code",
    [
        ("w1", "/remote/recipes/x", 200),
        ("w1", DeployError("conflict"), 409),
        ("w1", FileNotFoundError("nope"), 404),
        ("ghost", "never sent", 404),
        ("_host", "never sent", 400),
    ],
)
def test_a_creature_is_sent_to_a_machine_or_the_answer_says_why_not(
    monkeypatch, node, outcome, code
):
    async def deploy(_host, _node, _folder):
        if isinstance(outcome, Exception):
            raise outcome
        return outcome

    monkeypatch.setattr(nodes_mod, "deploy_creature_to_node", deploy)
    answer = _client(_Host(w1=_Machine(0))).post(
        f"/nodes/{node}/deploy/creature", json={"workspace_path": "/x"}
    )
    assert answer.status_code == code
    if code == 200:
        assert answer.json()["target_path"] == outcome
    else:
        assert answer.json()["detail"]
