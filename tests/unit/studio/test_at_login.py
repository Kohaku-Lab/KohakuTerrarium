"""Asking the machines of a host about their start at login, over real sockets."""

import os
from pathlib import Path

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from kohakuterrarium.api.auth.config import AuthConfig
from kohakuterrarium.api.deps import get_service_factory
from kohakuterrarium.api.routes.machines import clients as lab_clients
from kohakuterrarium.cli.worker.lab_client import running_worker
from kohakuterrarium.hosting.at_login.here import RunningHere, set_worker
from kohakuterrarium.hosting.at_login.worker import LoginStart
from kohakuterrarium.laboratory import ClientConfig
from tests.helpers.system.login_starts import SYSTEMS, open_host, use_system
from tests.helpers.waiting import wait_until

OFF = {"supported": True, "on": False, "gone": ""}
ON = {**OFF, "on": True}


@pytest.mark.parametrize("name", sorted(SYSTEMS))
async def test_a_machine_is_switched_from_its_host(name, tmp_path, monkeypatch):
    use_system(monkeypatch, name)
    start = LoginStart(tmp_path / "w")
    settings = {"host_url": "ws://h", "host_token": "first", "client_name": "gpu"}
    app = FastAPI()
    app.state.lab_mode, app.state.auth_config = "lab-host", AuthConfig()
    app.state.lab_token, app.state.lab_token_made = "first", True
    app.include_router(lab_clients.router, prefix="/lab")
    async with (
        open_host(tmp_path / "sessions") as (address, service, _tokens),
        AsyncClient(transport=ASGITransport(app), base_url="http://kt") as http,
    ):
        app.dependency_overrides[get_service_factory] = lambda: lambda: service

        async def states() -> dict:
            return (await http.get("/lab/clients/at-login")).json()["workers"]

        async def renew() -> str:
            reply = await http.post("/lab/pairing-tokens/rotate")
            assert reply.status_code == 200
            return reply.json()["token"]

        config = ClientConfig(client_name="gpu", host_url=address, token="first")
        async with running_worker(config, session_dir=str(tmp_path / "there")):
            linux = {"supported": False, "on": False, "gone": ""}
            assert await states() == {"gpu": linux}
            set_worker(RunningHere(start.home, settings, dict(os.environ)))
            assert await states() == {"gpu": OFF}
            await renew()
            assert start.settings() == {}

            reply = await http.put("/lab/clients/gpu/at-login", json={"on": True})
            assert (reply.status_code, reply.json()) == (200, ON)
            assert start.is_on() and start.settings() == settings
            assert await states() == {"gpu": ON}

            token = await renew()
            assert start.settings() == {**settings, "host_token": token}
            # The next start of the host brings a given token back.
            app.state.lab_token_made = False
            await renew()
            assert start.settings()["host_token"] == token

            Path(start.files / "keeper.py").unlink()
            gone = {"gpu": {**ON, "gone": str(start.files / "keeper.py")}}
            assert await states() == gone

        await wait_until(lambda: "gpu" not in service.connected_nodes(), timeout=10)
        assert await states() == gone
        reply = await http.put("/lab/clients/gpu/at-login", json={"on": False})
        assert reply.status_code == 404 and start.is_on()
