"""A server and one worker over real WebSockets, either of which can go away."""

from contextlib import asynccontextmanager
from types import SimpleNamespace

import httpx
from fastapi import FastAPI

from kohakuterrarium.api.answers.errors import add_error_handlers
from kohakuterrarium.api.caller.session_folders import SessionFolders
from kohakuterrarium.api.deps import (
    get_present_service,
    get_service,
    get_service_factory,
    resolve_request_session_dir,
)
from kohakuterrarium.api.node import make_node
from kohakuterrarium.api.routes.persistence import (
    fork,
    recently_deleted,
    saved,
    summary_edit,
)
from kohakuterrarium.api.routes.persistence.lists import open_sessions
from kohakuterrarium.api.routes.persistence.resume import resume
from kohakuterrarium.api.routes.sessions_v2 import active
from kohakuterrarium.laboratory._internal import client as lab_client
from kohakuterrarium.laboratory._internal.door import Door
from kohakuterrarium.laboratory._internal.transport.ws import WebSocketTransport
from kohakuterrarium.machines.answers import (
    TeamNotesLink,
    StudioDeployAdapter,
    TerrariumBroadcastAdapter,
    TerrariumGroupAdapter,
    TerrariumNodeAdapter,
    TerrariumOutputWireAdapter,
    TerrariumRuntimeAdapter,
    TerrariumSessionAdapter,
)
from kohakuterrarium.machines.answers._worker_session import WorkerSessionAttacher
from kohakuterrarium.studio.node.project_servers import follow_projects
from kohakuterrarium.terrarium import Terrarium
from tests.helpers.machines.lab_sockets import Wire, join
from tests.helpers.waiting import wait_until


def _serve_as_worker(engine, client, name, folder, *, older=False):
    """Have ``client`` answer for ``engine``, whose sessions are saved in ``folder``."""
    attacher = WorkerSessionAttacher(
        engine, client, session_dir=folder, worker_name=name
    )
    TerrariumRuntimeAdapter(engine, client, session_attacher=attacher)
    TerrariumSessionAdapter(engine, client, session_attacher=attacher)
    if not older:
        TerrariumNodeAdapter(engine, client)
        TerrariumOutputWireAdapter(engine, client)
        TerrariumGroupAdapter(engine, client)
        TeamNotesLink(engine, client)
    TerrariumBroadcastAdapter(engine, client)
    StudioDeployAdapter(engine, client)
    return attacher


async def _end_worker(engine, client, attacher):
    await client.stop()
    attacher.close_all()
    attacher.shelf.close()
    await engine.shutdown()


@asynccontextmanager
async def another_worker(one, name, folder):
    """A second worker of the server ``one``; yields its engine."""
    client, engine = await join(one.door, name), Terrarium()
    attacher = _serve_as_worker(engine, client, name, folder)
    await wait_until(lambda: name in one.service.connected_nodes())
    try:
        yield engine
    finally:
        await _end_worker(engine, client, attacher)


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
    one.folders = SessionFolders(sessions)
    app = FastAPI()
    app.dependency_overrides[get_service] = lambda: one.service
    app.dependency_overrides[get_present_service] = lambda: one.service
    app.dependency_overrides[get_service_factory] = lambda: lambda: one.service
    app.dependency_overrides[resolve_request_session_dir] = lambda: sessions
    app.include_router(active.router, prefix="/sessions/active")
    app.include_router(open_sessions.router, prefix="/sessions")
    app.include_router(recently_deleted.router, prefix="/sessions")
    app.include_router(saved.router, prefix="/sessions")
    app.include_router(summary_edit.router, prefix="/sessions")
    app.include_router(fork.router, prefix="/sessions")
    app.include_router(resume.router, prefix="/sessions")
    add_error_handlers(app)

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
        await wait_until(lambda: "w1" in one.service.connected_nodes())

    await start()
    async with Wire(one.door) as wire:
        one.wire = wire
        worker = []

        async def start_worker():
            client = one.client = await join(one.door, "w1", over=wire)
            engine = one.engine = follow_projects(Terrarium())
            attacher = _serve_as_worker(engine, client, "w1", there, older=older)
            attacher.catch_up()
            worker[:] = engine, client, attacher
            await is_back()

        await start_worker()

        async def leave():
            wire.cut()
            await wait_until(lambda: "w1" not in one.service.connected_nodes())

        async def come_back():
            wire.repair()
            await is_back()

        async def restart_worker():
            """End the program of a worker that left; a new one, ``one.engine``, joins."""
            await _end_worker(*worker)
            wire.repair()
            await start_worker()

        async def restart_host():
            await stop()
            await start()
            wire._port = one.door._server.local_addr[1]

        one.leave, one.come_back, one.restart_host = leave, come_back, restart_host
        one.restart_worker = restart_worker
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://kt") as http:
            one.http = http
            try:
                yield one
            finally:
                await _end_worker(*worker)
                await stop()
