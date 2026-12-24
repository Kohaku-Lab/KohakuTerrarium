"""What the list of saved sessions says about those that ran on a worker."""

import asyncio
from types import SimpleNamespace

import httpx
import pytest
from fastapi import FastAPI

from kohakuterrarium.api.deps import get_service
from kohakuterrarium.api.routes.persistence.saved import router
from kohakuterrarium.api.session_folders import SessionFolders, get_session_folders
from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.laboratory.adapters._worker_session import WorkerSessionAttacher
from kohakuterrarium.laboratory.adapters.terrarium.runtime import (
    TerrariumRuntimeAdapter,
)
from kohakuterrarium.laboratory.adapters.terrarium.session import (
    TerrariumSessionAdapter,
)
from kohakuterrarium.session import run_state
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.sync import SessionMirrorWriter
from kohakuterrarium.terrarium import Terrarium
from kohakuterrarium.terrarium.multi_node.service import MultiNodeTerrariumService
from tests.helpers.lab_sockets import join, laboratory

pytestmark = pytest.mark.timeout(60)


async def start_worker(host, folder, monkeypatch, boot):
    """A worker process ``w1`` as ``kt lab-client`` puts it together."""
    monkeypatch.setattr(run_state, "BOOT_ID", boot)
    node, engine = await join(host, "w1"), Terrarium()
    sessions = WorkerSessionAttacher(engine, node, session_dir=folder, worker_name="w1")
    TerrariumRuntimeAdapter(engine, node, session_attacher=sessions)
    TerrariumSessionAdapter(engine, node, session_attacher=sessions)
    sessions.catch_up()
    return SimpleNamespace(node=node, engine=engine, sessions=sessions)


async def end(worker, *, orderly):
    """End the process; one that is killed has nothing recorded about it."""
    if orderly:
        await worker.sessions.finish()
    else:
        worker.sessions.close_all()
        worker.engine._session_stores.clear()
    await worker.node.stop()
    await worker.engine.shutdown()


@pytest.mark.parametrize("written", [True, False])
async def test_the_list_tells_a_running_session_from_one_whose_machine_died(
    tmp_path, monkeypatch, written
):
    """Also when it died before the last events it had sent were in its own file."""
    if not written:
        monkeypatch.setattr(SessionStore, "DEFAULT_FLUSH_EVERY_N_SECONDS", 0)
    async with laboratory() as (host,):
        service = MultiNodeTerrariumService(host=host)
        mirror = SessionMirrorWriter(host, tmp_path / "mirror")
        service._record.saved_owner = mirror.owner_of
        app = FastAPI()
        app.include_router(router, prefix="/saved")
        service.mirror = mirror
        app.dependency_overrides[get_service] = lambda: service
        app.dependency_overrides[get_session_folders] = lambda: SessionFolders(tmp_path)
        transport = httpx.ASGITransport(app=app)
        client = httpx.AsyncClient(transport=transport, base_url="http://kt")

        async def shown():
            with monkeypatch.context() as as_host:
                as_host.setattr(run_state, "BOOT_ID", "the host's process")
                found = await client.get("/saved?refresh=true&full_rescan=true")
            return {
                row["agents"][0]: row["stop_reason"] or row["lifecycle"].get("live")
                for row in found.json()["sessions"]
            }

        async def shows(expected):
            for _ in range(50):
                if (seen := await shown()) == expected:
                    return
                await asyncio.sleep(0.1)
            assert seen == expected

        worker = await start_worker(host, tmp_path / "w1", monkeypatch, "first")
        try:
            service.add_remote("w1")
            infos = {}
            for name in ("alice", "bob", "carol"):
                config = AgentConfig(name=name)
                infos[name] = await service.add_creature(config, on_node="w1")
            await shows({"alice": True, "bob": True, "carol": True})

            body = {"graph_id": infos["bob"].graph_id}
            answer = await host.request(
                to_node="w1", namespace="terrarium.session", type="unload", body=body
            )
            assert answer["ok"] is True
            await service.list_creatures()
            await shows({"alice": True, "bob": "user", "carol": True})

            await end(worker, orderly=False)
            service.drop_remote("w1")
            await shows({"alice": "away", "bob": "user", "carol": "away"})

            worker = await start_worker(host, tmp_path / "w1", monkeypatch, "second")
            service.add_remote("w1")
            await service.list_creatures()
            await shows({"alice": "crash", "bob": "user", "carol": "crash"})

            dave = AgentConfig(name="dave")
            await service.add_creature(dave, on_node="w1")
            stopped = {"alice": "crash", "bob": "user", "carol": "crash"}
            await shows({**stopped, "dave": True})
            await end(worker, orderly=True)
            service.drop_remote("w1")
            await shows({**stopped, "dave": "shutdown"})
        finally:
            await client.aclose()
            await worker.node.stop()
            await worker.engine.shutdown()
            mirror.close()
