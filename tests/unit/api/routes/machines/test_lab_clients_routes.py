"""``/api/lab``: an operator sends a worker away and keeps it out."""

from types import SimpleNamespace

import httpx
import pytest
from fastapi import FastAPI

from kohakuterrarium.api.auth.config import AuthConfig
from kohakuterrarium.api.deps import set_service
from kohakuterrarium.api.routes.machines import clients as lab_clients
from kohakuterrarium.laboratory._internal import client
from kohakuterrarium.testing.terrarium import TestTerrariumBuilder
from tests.helpers.machines.node_link import WORKER, node_under_test
from tests.helpers.waiting import wait_until


def _client():
    app = FastAPI()
    app.state.lab_mode = "lab-host"
    app.state.auth_config = AuthConfig()
    app.include_router(lab_clients.router, prefix="/lab")
    transport = httpx.ASGITransport(app=app)
    return httpx.AsyncClient(transport=transport, base_url="http://kt")


@pytest.fixture(autouse=True)
def _no_service_after():
    yield
    set_service(None)


async def test_a_worker_that_is_too_old_to_stay_off_connects_again(monkeypatch):
    monkeypatch.setattr(client, "LAB_PROTOCOL_VERSION", "1.0")
    engine = await TestTerrariumBuilder().with_creature("alice").build()
    async with node_under_test(engine, "cluster") as node:
        set_service(SimpleNamespace(host=node.host))
        here = node.host._clients
        first = here[WORKER]
        async with _client() as web:
            sent = await web.post(f"/lab/clients/{WORKER}/disconnect")
        assert sent.json()["stays_off"] is False
        await wait_until(lambda: here.get(WORKER) not in (None, first), timeout=20)


async def test_a_worker_is_sent_away_or_kept_out_until_it_may_come_back():
    engine = await TestTerrariumBuilder().with_creature("alice").build()
    async with node_under_test(engine, "cluster") as node:
        set_service(SimpleNamespace(host=node.host))
        here = node.host._clients
        async with _client() as web:
            first = here[WORKER]
            sent = await web.post(f"/lab/clients/{WORKER}/disconnect")
            assert sent.json()["stays_off"] is True
            again = f"/lab/clients/{WORKER}/connect-again"
            assert (await web.post(again)).status_code == 200
            await wait_until(lambda: here.get(WORKER) not in (None, first), timeout=20)
            blocked = await web.post(
                f"/lab/clients/{WORKER}/block", json={"reason": "noisy"}
            )
            assert blocked.json()["reason"] == "noisy"
            assert WORKER not in here
            listed = (await web.get("/lab/clients/blocklist")).json()["blocked"]
            assert listed == [WORKER]
            await web.delete(f"/lab/clients/blocklist/{WORKER}")
            assert (await web.get("/lab/clients/blocklist")).json()["blocked"] == []
