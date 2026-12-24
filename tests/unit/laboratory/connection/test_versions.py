"""Which laboratory versions fit together, through real sockets."""

import asyncio
from functools import partial

import httpx
import pytest

from kohakuterrarium.api.app import create_app
from kohakuterrarium.laboratory._internal import client as client_module
from kohakuterrarium.laboratory._internal.client import (
    ProtocolMismatchError,
    ServiceNotAvailableError,
)
from kohakuterrarium.laboratory._internal.protocol import (
    LAB_PROTOCOL_VERSION,
    host_can_serve,
)
from tests.helpers.lab_sockets import join, laboratory

pytestmark = pytest.mark.timeout(60)

MAJOR, MINOR = map(int, LAB_PROTOCOL_VERSION.split("."))
NEWER = f"{MAJOR}.{MINOR + 1}"


def test_a_worker_fits_a_host_that_is_as_new_or_newer():
    assert host_can_serve("1.1", "1.1")
    assert host_can_serve("1.9", "1.10")
    assert host_can_serve("1.9", "2.0")
    assert not host_can_serve("1.10", "1.9")
    assert not host_can_serve("2.0", "1.9")
    assert not host_can_serve("new", "1.9")


async def test_only_a_worker_with_a_newer_laboratory_is_refused(monkeypatch, caplog):
    async with laboratory() as (host,):
        monkeypatch.setattr(client_module, "LAB_PROTOCOL_VERSION", "1.0")
        older = await join(host, "older")
        monkeypatch.setattr(client_module, "LAB_PROTOCOL_VERSION", NEWER)
        with pytest.raises(ProtocolMismatchError) as refused:
            await join(host, "newer")
        assert host.alive_clients() == {"older"}
        assert "update KohakuTerrarium on the host" in str(refused.value)
        assert f"host {LAB_PROTOCOL_VERSION}, of this machine {NEWER}" in str(
            refused.value
        )
        assert "update KohakuTerrarium here" in caplog.text
        await older.stop()


async def test_an_older_worker_is_not_waited_for_when_it_cannot_answer(monkeypatch):
    """A worker of laboratory 1.0 says nothing to a request it has no service for."""
    async with laboratory() as (host,):
        monkeypatch.setattr(client_module, "LAB_PROTOCOL_VERSION", "1.0")
        older = await join(host, "older")

        async def answer(message):
            return {"asked": message.type}

        async def silent(message):
            await asyncio.Event().wait()

        older.register_app_extension("terrarium.runtime", answer)
        older.register_app_extension("terrarium.node", silent)
        ask = partial(host.request, to_node="older", body={}, timeout=3600)
        assert await ask(namespace="terrarium.runtime", type="x") == {"asked": "x"}
        with pytest.raises(ServiceNotAvailableError, match="older.*update"):
            await asyncio.wait_for(ask(namespace="terrarium.node", type="call"), 2)
        await older.stop()


async def test_the_status_shows_both_versions_of_every_machine():
    app = create_app(lab_mode="lab-host", lab_bind="127.0.0.1:0", lab_token="t")
    async with app.router.lifespan_context(app):
        worker = await join(app.state.lab_door, "w1", "t", kt_version="9.8.7")
        try:
            transport = httpx.ASGITransport(app=app)
            async with httpx.AsyncClient(
                transport=transport, base_url="http://127.0.0.1"
            ) as page:
                status = (await page.get("/api/lab/status")).json()
        finally:
            await worker.stop()
    [row] = status["clients"]
    assert (row["lab_version"], row["kt_version"]) == (LAB_PROTOCOL_VERSION, "9.8.7")
    assert status["lab_version"] == LAB_PROTOCOL_VERSION
    assert status["kt_version"]
