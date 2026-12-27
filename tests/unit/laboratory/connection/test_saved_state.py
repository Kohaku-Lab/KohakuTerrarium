"""What the list of saved sessions says about those that ran on a worker."""

import asyncio
from types import SimpleNamespace

import httpx
import pytest
from fastapi import FastAPI

import kohakuterrarium.api.node as host_nodes
from kohakuterrarium.api.caller.session_folders import (
    SessionFolders,
    get_session_folders,
)
from kohakuterrarium.api.deps import get_service
from kohakuterrarium.api.routes.persistence.saved import router
from kohakuterrarium.core.config.settings import keep_setting, saved_settings
from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.machines.answers import _worker_session
from kohakuterrarium.machines.answers._worker_session import WorkerSessionAttacher
from kohakuterrarium.machines.answers.terrarium.runtime import (
    TerrariumRuntimeAdapter,
)
from kohakuterrarium.machines.answers.terrarium.session import (
    TerrariumSessionAdapter,
)
from kohakuterrarium.session import run_state
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.sync import SessionMirrorWriter
from kohakuterrarium.studio.sessions import lifecycle
from kohakuterrarium.studio.sessions.stop import marks
from kohakuterrarium.terrarium import Terrarium
from kohakuterrarium.terrarium.multi_node.service import MultiNodeTerrariumService
from tests.helpers.machines.host_and_worker import host_and_worker
from tests.helpers.machines.lab_sockets import join, laboratory
from tests.helpers.waiting import wait_until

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
    """Also when it died before the last events it had sent were in its own file.

    This host brings nothing back by itself.
    """
    monkeypatch.setenv("KT_AUTO_RESUME", "0")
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
            for _ in range(100):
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


async def test_what_a_host_failed_to_take_in_is_not_said_to_be_on_its_way(
    tmp_path, monkeypatch
):
    """Nothing brings it back, so the user is told that it ended and can resume it."""
    async with host_and_worker(tmp_path, monkeypatch) as one:
        started = await lifecycle.start_creature(
            one.service, config=AgentConfig(name="ann"), on_node="w1"
        )
        copy = one.service.mirror.path_of(started.session_id)
        await wait_until(copy.exists, timeout=10)
        failed = []

        async def fails(_service, node_id):
            failed.append(node_id)
            raise OSError("a file of the team cannot be read")

        monkeypatch.setattr(host_nodes, "bring_members_back", fails)
        await one.leave()
        # The process dies: nothing is recorded about the end.
        one.engine._session_stores.clear()
        monkeypatch.setattr(run_state, "BOOT_ID", "the next one")
        await one.restart_worker()
        await wait_until(lambda: failed == ["w1"], timeout=10)

        async def says():
            found = await one.http.get("/sessions?refresh=true&full_rescan=true")
            [row] = found.json()["sessions"]
            return row["stop_reason"]

        deadline = asyncio.get_running_loop().time() + 10
        while (now := await says()) != "crash":
            assert asyncio.get_running_loop().time() < deadline, now
            await asyncio.sleep(0.05)


async def test_a_worker_that_ends_soon_after_a_crash_says_first_what_became_of_all(
    tmp_path, monkeypatch
):
    """Of every session the crash ended, not only of the one it is sending."""
    async with laboratory() as (host,):
        service = MultiNodeTerrariumService(host=host)
        mirror = SessionMirrorWriter(host, tmp_path / "mirror")
        worker = await start_worker(host, tmp_path / "w1", monkeypatch, "first")
        try:
            service.add_remote("w1")
            graphs = [
                (
                    await service.add_creature(AgentConfig(name=name), on_node="w1")
                ).graph_id
                for name in ("alice", "carol")
            ]
            for graph_id in graphs:
                await wait_until(lambda: mirror.path_of(graph_id).exists())
            await end(worker, orderly=False)

            begun, ending = asyncio.Event(), asyncio.Event()
            complete = _worker_session.complete_mirror

            async def held(node, session_id, path, **more):
                begun.set()
                await ending.wait()
                return await complete(node, session_id, path, **more)

            monkeypatch.setattr(_worker_session, "complete_mirror", held)
            worker = await start_worker(host, tmp_path / "w1", monkeypatch, "second")
            await asyncio.wait_for(begun.wait(), 10)
            leaving = asyncio.create_task(end(worker, orderly=True))
            await asyncio.sleep(0)
            ending.set()
            await leaving
            told = [
                run_state.read_lifecycle(mirror.store_for(graph_id).meta)
                for graph_id in graphs
            ]
            assert [one["stop_reason"] for one in told] == ["crash", "crash"]
        finally:
            await worker.node.stop()
            await worker.engine.shutdown()
            mirror.close()


async def test_what_a_worker_noted_before_a_crash_reaches_the_copy(
    tmp_path, monkeypatch
):
    """What was changed in the copy while the worker was away stays as it is there."""
    async with laboratory() as (host,):
        service = MultiNodeTerrariumService(host=host)
        mirror = SessionMirrorWriter(host, tmp_path / "mirror")
        worker = await start_worker(host, tmp_path / "w1", monkeypatch, "first")
        try:
            service.add_remote("w1")
            alice = await service.add_creature(AgentConfig(name="alice"), on_node="w1")
            sid = alice.graph_id
            store = worker.engine._session_stores[sid]
            store.meta.update({"pinned": "no", "note": "old", "color": "red"})
            keep_setting(store, "alice:llm_profile", "small")
            keep_setting(store, "alice:tool_options", {"bash": {"wait": 1}})
            ended = marks.stopped_mark(end_conversation=True)
            marks.set_mark(store, ended)
            await worker.engine.checkpoint_graph(sid)
            await wait_until(
                lambda: mirror.path_of(sid).exists()
                and mirror.store_for(sid).meta.get("color") == "red"
                and mirror.store_for(sid).state.get("alice:tool_options")
            )
            worker.sessions.close_all()
            store.meta.update({"name": "Later", "pinned": "yes", "note": "of w1"})
            # Opened again there, which nobody heard, and ended here once more.
            marks.set_mark(store, (True, "running"))
            marks.mark_copies([mirror.path_of(sid)], ended)
            keep_setting(store, "alice:disabled_tools", ["bash"])
            keep_setting(store, "alice:tool_options", {"bash": {"wait": 2}})
            keep_setting(store, "alice:llm_profile", "large")
            mirror.store_for(sid).state["alice:llm_profile"] = "of the host"
            mirror.store_for(sid).meta["note"] = "of the host"
            mirror.store_for(sid).meta.delete("color")
            await end(worker, orderly=False)

            worker = await start_worker(host, tmp_path / "w1", monkeypatch, "second")
            await asyncio.wait_for(worker.engine._records_sent(sid), 10)
            copy = mirror.store_for(sid).meta
            keys = ("name", "pinned", "note", "color")
            assert [copy.get(key) for key in keys] == [
                "Later",
                "yes",
                "of the host",
                None,
            ]
            assert (
                saved_settings(mirror.store_for(sid))["alice"].items()
                >= {
                    "disabled_tools": ["bash"],
                    "tool_options": {"bash": {"wait": 2}},
                    "llm_profile": "of the host",
                }.items()
            )
            assert run_state.read_lifecycle(copy)["stop_reason"] == "crash"
            assert marks.read_mark(mirror.store_for(sid)) == ended
        finally:
            await worker.node.stop()
            await worker.engine.shutdown()
            mirror.close()
