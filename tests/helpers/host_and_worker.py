"""A server and one worker over real WebSockets, either of which can go away."""

from contextlib import asynccontextmanager
from types import SimpleNamespace

import httpx
from fastapi import FastAPI

from kohakuterrarium.api.deps import get_service, resolve_request_session_dir
from kohakuterrarium.api.node import make_node
from kohakuterrarium.api.routes.persistence import saved
from kohakuterrarium.laboratory._internal import client as lab_client
from kohakuterrarium.laboratory._internal.door import Door
from kohakuterrarium.laboratory._internal.transport.ws import WebSocketTransport
from kohakuterrarium.laboratory.adapters import (
    StudioDeployAdapter,
    TerrariumBroadcastAdapter,
    TerrariumNodeAdapter,
    TerrariumRuntimeAdapter,
    TerrariumSessionAdapter,
)
from kohakuterrarium.laboratory.adapters._worker_session import WorkerSessionAttacher
from kohakuterrarium.terrarium import Terrarium
from tests.helpers.lab_sockets import Wire, join
from tests.helpers.waiting import wait_until


@asynccontextmanager
async def host_and_worker(tmp_path, monkeypatch, *, older=False):
    """A server with its routes, and the worker ``w1`` with a session folder of its own.

    An ``older`` one has laboratory 1.0: files in its settings folder, no operations.
    """
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path / "config"))
    sessions, there = tmp_path / "sessions", tmp_path / "w1"
    if older:
        there = tmp_path / "config" / "sessions"
        monkeypatch.setattr(lab_client, "LAB_PROTOCOL_VERSION", "1.0")
    one = SimpleNamespace(sessions=sessions, there=there)
    app = FastAPI()
    app.dependency_overrides[get_service] = lambda: one.service
    app.dependency_overrides[resolve_request_session_dir] = lambda: sessions
    app.include_router(saved.router, prefix="/sessions")

    async def start():
        node = one.node = make_node(sessions)
        one.service = node.service
        await node.begin()
        # As in the server, the first worker that joins opens it.
        one.door = Door(WebSocketTransport(), lambda _token: node.open())
        await one.door.open("127.0.0.1", 0)

    async def stop():
        await one.door.close()
        await one.node.stop()

    async def is_back():
        await wait_until(lambda: "w1" in one.service.connected_nodes(), timeout=10)

    await start()
    async with Wire(one.door) as wire:
        one.wire = wire
        client = one.client = await join(one.door, "w1", over=wire)
        engine = one.engine = Terrarium()
        attacher = WorkerSessionAttacher(
            engine, client, session_dir=there, worker_name="w1"
        )
        TerrariumRuntimeAdapter(engine, client, session_attacher=attacher)
        TerrariumSessionAdapter(engine, client, session_attacher=attacher)
        if not older:
            TerrariumNodeAdapter(engine, client)
        TerrariumBroadcastAdapter(engine, client)
        StudioDeployAdapter(engine, client)
        await is_back()

        async def leave():
            wire.cut()
            await wait_until(
                lambda: "w1" not in one.service.connected_nodes(), timeout=10
            )

        async def come_back():
            wire.repair()
            await is_back()

        async def restart_host():
            await stop()
            await start()
            wire._port = one.door._server.local_addr[1]

        one.leave, one.come_back, one.restart_host = leave, come_back, restart_host
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://kt") as http:
            one.http = http
            try:
                yield one
            finally:
                await client.stop()
                attacher.close_all()
                attacher.shelf.close()
                await engine.shutdown()
                await stop()
