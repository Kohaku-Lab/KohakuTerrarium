"""A worker without the runtime service does not hold up or hide the others."""

import asyncio
import logging
import time
from types import SimpleNamespace

import httpx
import pytest
from fastapi import FastAPI

from kohakuterrarium.api.deps import get_service
from kohakuterrarium.api.routes.machines import nodes
from kohakuterrarium.api.routes.sessions_v2 import active
from kohakuterrarium.api.caller.session_folders import SessionFolders
from kohakuterrarium.api.ws import changes
from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.laboratory._internal.client import ClientConnector
from kohakuterrarium.laboratory._internal.host import HostEngine
from kohakuterrarium.laboratory._internal.transport.inproc import InProcTransport
from kohakuterrarium.machines.answers.terrarium.events import TerrariumEventsAdapter
from kohakuterrarium.machines.answers.terrarium.runtime import (
    TerrariumRuntimeAdapter,
)
from kohakuterrarium.laboratory.config import ClientConfig, HostConfig
from kohakuterrarium.studio.sessions.registry import meta_for
from kohakuterrarium.terrarium import EventKind, LocalTerrariumService, Terrarium
from kohakuterrarium.terrarium.multi_node.service import MultiNodeTerrariumService
from kohakuterrarium.terrarium.multi_node.routing import resolve_graph_home
from kohakuterrarium.terrarium.multi_node.soon import list_soon
from tests.helpers.waiting import wait_until
from kohakuterrarium.terrarium.multi_node import late as late_answers

SILENT = "wörker, 2"


@pytest.fixture
async def cluster():
    """``(service, engine of w1, connector of the worker without services)``."""
    InProcTransport._clear_registry()
    host = HostEngine(HostConfig(bind_host="h", bind_port=1), InProcTransport())
    await host.start()
    here = Terrarium()
    service = MultiNodeTerrariumService(host=host, engine=here)
    workers = {}
    for name in ("w1", SILENT):
        config = ClientConfig(client_name=name, host_url="h:1", token="")
        workers[name] = ClientConnector(config, InProcTransport())
    engine = Terrarium()
    TerrariumRuntimeAdapter(engine, workers["w1"])
    TerrariumEventsAdapter(engine, workers["w1"])
    try:
        for name, worker in workers.items():
            await worker.start()
            service.add_remote(name)
        yield service, engine, workers[SILENT]
    finally:
        for worker in workers.values():
            await worker.stop()
        await host.stop()
        await engine.shutdown()
        await here.shutdown()
        InProcTransport._clear_registry()


async def test_the_lists_show_the_other_nodes_and_name_the_silent_one(cluster, caplog):
    service, engine, silent = cluster
    alice = await engine.add_creature(AgentConfig(name="alice"))
    lost = "a session of the silent worker"
    for sid, node in ((alice.graph_id, "w1"), (lost, SILENT)):
        meta_for(service)[sid] = {"name": sid, "on_node": node, "creature_id": "c"}
    app = FastAPI()
    app.state.lab_mode = "lab-host"
    app.dependency_overrides[get_service] = lambda: service
    app.include_router(active.router, prefix="/active")
    app.include_router(nodes.router, prefix="/nodes")
    transport = httpx.ASGITransport(app)
    caplog.set_level(logging.INFO, "kohakuterrarium")
    async with httpx.AsyncClient(transport=transport, base_url="http://t") as client:
        started = time.monotonic()
        answers = [await client.get("/active") for _ in range(3)]
        rows = (await client.get("/nodes")).json()["nodes"]
        assert time.monotonic() - started < 20
        for answer in answers:
            assert {(r["session_id"], r["node_id"]) for r in answer.json()} == {
                (alice.graph_id, "w1"),
                (lost, SILENT),
            }
            assert answer.headers["X-KT-Unanswered-Nodes"] == "w%C3%B6rker%2C%202"
        assert [r["status"] for r in rows] == ["online", "online", "unreachable"]
        assert [r["creatures"] for r in rows] == [0, 1, None]
        assert rows[2]["error"] == (
            f"node {SILENT!r} does not offer 'terrarium.runtime'"
        )
        # A list that is read again and again does not fill the log.
        said = [r for r in caplog.records if "did not list" in r.getMessage()]
        assert len(said) == 1 and said[0].exc_info is None

        # Graphs of the other workers are found past the silent one.
        assert (await service.get_graph(alice.graph_id)).graph_id == alice.graph_id
        assert await resolve_graph_home(service, alice.graph_id) == "w1"
        assert await service.get_graph("nowhere") is None
        assert await service.list_channels("nowhere") == ()

        # The worker registers its services late: the next read has it.
        late = Terrarium()
        TerrariumRuntimeAdapter(late, silent)
        answer = await client.get("/active")
        assert "X-KT-Unanswered-Nodes" not in answer.headers
        rows = (await client.get("/nodes")).json()["nodes"]
        assert [r["status"] for r in rows] == ["online"] * 3
        await late.shutdown()


async def test_all_machines_are_asked_at_once(cluster, monkeypatch):
    service, engine, silent = cluster
    await engine.add_creature(AgentConfig(name="alice"))
    late = Terrarium()
    TerrariumRuntimeAdapter(late, silent)
    together, listed = asyncio.Barrier(3), LocalTerrariumService.list_creatures

    async def when_all_are_asked(self):
        await together.wait()
        return await listed(self)

    monkeypatch.setattr(LocalTerrariumService, "list_creatures", when_all_are_asked)
    monkeypatch.setattr(late_answers, "SOON_SECONDS", 30)
    found, late_ones = await list_soon(service)
    assert ([one.name for one in found], late_ones) == (["alice"], set())
    await late.shutdown()


async def test_a_departed_worker_is_not_named(cluster):
    service, _engine, _silent = cluster
    listing = asyncio.create_task(service.list_creatures())
    await asyncio.sleep(0)
    service.drop_remote(SILENT)
    await listing
    assert service.unanswered_nodes() == {}
    service.add_remote(SILENT)
    await service.list_creatures()
    assert set(service.unanswered_nodes()) == {SILENT}
    service.drop_remote(SILENT)
    assert service.unanswered_nodes() == {}


async def test_who_listens_hears_every_machine_to_its_end(cluster):
    """The one that cannot be heard is asked once, and holds up nobody."""
    service, engine, _silent = cluster
    asked, heard = [], []
    for node, remote in service._remotes.items():

        def counted(*args, _name=node, _real=remote.subscribe):
            asked.append(_name)
            return _real(*args)

        remote.subscribe = counted

    async def listen():
        async for event in service.subscribe():
            heard.append((event.kind, event.creature_id))

    listening = asyncio.create_task(listen())
    await wait_until(lambda: len(asked) == len(service._remotes))
    await asyncio.sleep(0.05)
    alice = await engine.add_creature(AgentConfig(name="alice"))
    started = (EventKind.CREATURE_STARTED, alice.creature_id)
    await wait_until(lambda: started in heard)
    await engine.shutdown()
    await service.engine.shutdown()
    await asyncio.wait_for(listening, 10)
    assert sorted(asked) == sorted(service._remotes)
    assert service.on_remote == []


@pytest.mark.parametrize("hangs", [False, True])
async def test_a_silent_worker_does_not_make_the_lists_change(
    cluster, hangs, monkeypatch, tmp_path
):
    """``/ws/changes`` reads the same lists beat after beat past a silent worker."""
    service, engine, silent = cluster
    if hangs:

        async def never(_message):
            await asyncio.Event().wait()

        silent.register_app_extension("terrarium.runtime", never)
        service._remotes[SILENT]._timeout = 0.01
    alice = await engine.add_creature(AgentConfig(name="alice"))
    lost = "a session of the silent worker"
    for sid, node, one in (
        (alice.graph_id, "w1", alice.creature_id),
        (lost, SILENT, "c"),
    ):
        meta_for(service)[sid] = {"name": sid, "on_node": node, "creature_id": one}
    monkeypatch.setattr(changes, "SETTLE_SECONDS", 10)
    # The beats of the test follow each other at once; none takes what the last one read.
    monkeypatch.setattr(changes, "SHARED_SECONDS", 0)
    monkeypatch.setattr(changes, "get_service", lambda *_: service)
    # A slow computer is no late machine; the one that hangs has a limit of its own.
    monkeypatch.setattr(late_answers, "SOON_SECONDS", 30)
    # The first read takes in what the workers run; from then on nothing changes.
    await active.active_session_rows(service)
    names = ["runtime_graph", "active_sessions", "open_sessions", "projects"]
    names += [f"session:{alice.graph_id}", f"session:{lost}"]
    watch = changes.Watch(
        changes.Caller(
            SimpleNamespace(app=FastAPI()), None, SessionFolders(tmp_path), ()
        ),
        lambda: None,
    )
    watch.choose(names)
    assert await watch.settle() == (True, [])
    assert watch.kinds == names
    for _ in range(3):
        watch.beat(0)
        assert await watch.settle() == (False, [])
    meta_for(service)[lost]["name"] = "renamed"
    watch.beat(1)
    _, changed = await watch.settle()
    assert {"active_sessions", "open_sessions", f"session:{lost}"} <= set(changed)
    assert f"session:{alice.graph_id}" not in changed
