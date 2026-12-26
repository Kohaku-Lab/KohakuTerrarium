"""``/api/lab``: an operator sends a worker away, keeps it out, and changes the token."""

import asyncio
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


def _client(mode):
    app = FastAPI()
    app.state.lab_mode = mode
    app.state.lab_token, app.state.lab_token_made = "initial-token", False
    app.state.auth_config = AuthConfig()
    app.include_router(lab_clients.router, prefix="/lab")
    transport = httpx.ASGITransport(app=app)
    return app, httpx.AsyncClient(transport=transport, base_url="http://kt")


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
        _app, web = _client("lab-host")
        async with web:
            sent = await web.post(f"/lab/clients/{WORKER}/disconnect")
        assert sent.json()["stays_off"] is False
        await wait_until(lambda: here.get(WORKER) not in (None, first), timeout=20)


async def test_a_worker_is_sent_away_and_kept_out_until_it_may_come_back():
    engine = await TestTerrariumBuilder().with_creature("alice").build()
    async with node_under_test(engine, "cluster") as node:
        set_service(SimpleNamespace(host=node.host))
        here = node.host._clients
        _app, web = _client("lab-host")
        async with web:
            unknown = await web.post("/lab/clients/nosuch/disconnect")
            assert unknown.status_code == 404 and WORKER in here
            first = here[WORKER]
            sent = await web.post(f"/lab/clients/{WORKER}/disconnect")
            assert sent.json()["stays_off"] is True
            again = f"/lab/clients/{WORKER}/connect-again"
            assert (await web.post(again)).status_code == 200
            await wait_until(lambda: here.get(WORKER) not in (None, first), timeout=20)
            assert (await web.post(again)).status_code == 404

            blocked = await web.post(
                f"/lab/clients/{WORKER}/block", json={"reason": "noisy"}
            )
            assert blocked.json()["reason"] == "noisy"
            assert WORKER not in here
            listed = (await web.get("/lab/clients/blocklist")).json()["blocked"]
            assert listed == [WORKER]
            await asyncio.sleep(0)
            await web.delete(f"/lab/clients/blocklist/{WORKER}")
            assert (await web.get("/lab/clients/blocklist")).json()["blocked"] == []


async def test_a_new_token_is_the_one_that_counts():
    set_service(SimpleNamespace(host=None))
    app, web = _client("lab-host")
    async with web:
        made = (await web.post("/lab/pairing-tokens/rotate")).json()["token"]
    assert made != "initial-token" and app.state.lab_token == made


async def test_a_server_that_takes_no_workers_has_none_of_it():
    _app, web = _client("standalone")
    async with web:
        for path in ("clients/x/disconnect", "pairing-tokens/rotate"):
            assert (await web.post(f"/lab/{path}")).status_code == 404
