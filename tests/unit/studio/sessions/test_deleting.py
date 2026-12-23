"""Unit tests for :mod:`kohakuterrarium.studio.sessions.deleting`.

A host and a worker over real WebSockets, driven through the routes of the server.
"""

import asyncio
import shutil
from contextlib import asynccontextmanager
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest
from fastapi import FastAPI

from kohakuterrarium.api.deps import get_service, resolve_request_session_dir
from kohakuterrarium.api.node import make_node
from kohakuterrarium.api.routes.persistence import saved
from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.laboratory._internal.door import Door
from kohakuterrarium.laboratory._internal.transport.ws import WebSocketTransport
from kohakuterrarium.laboratory.adapters import (
    StudioDeployAdapter,
    TerrariumNodeAdapter,
    TerrariumRuntimeAdapter,
    TerrariumSessionAdapter,
)
from kohakuterrarium.laboratory.adapters._worker_session import WorkerSessionAttacher
from kohakuterrarium.session.path_list import PathList
from kohakuterrarium.session.resume.staged import staged_path
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.lifecycle.version import FORMAT_VERSION
from kohakuterrarium.session.store.records.artifacts import artifacts_folder
from kohakuterrarium.session.sync import SAVED_PATHS_FILE
from kohakuterrarium.studio.node.sessions import deleting as on_node
from kohakuterrarium.studio.persistence.deletion import (
    delete_saved,
    describe_deletion,
    waiting_copies,
)
from kohakuterrarium.studio.persistence.store import delete_session_files
from kohakuterrarium.studio.sessions import lifecycle
from kohakuterrarium.studio.sessions.deleting import delete_waiting_copies
from kohakuterrarium.studio.sessions.registry import meta_for
from kohakuterrarium.terrarium import Terrarium
from tests.helpers.lab_sockets import Wire, join
from tests.helpers.old_sessions import OLD_FORMAT
from tests.helpers.waiting import wait_until

PICTURE = "generated_images/cat.png"


@asynccontextmanager
async def _host_and_worker(tmp_path, monkeypatch):
    """A server with its routes, and the worker ``w1`` with a session folder of its own."""
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path / "config"))
    sessions, there = tmp_path / "sessions", tmp_path / "w1"
    one = SimpleNamespace(sessions=sessions, there=there)
    app = FastAPI()
    app.dependency_overrides[get_service] = lambda: one.service
    app.dependency_overrides[resolve_request_session_dir] = lambda: sessions
    app.include_router(saved.router, prefix="/sessions")

    async def start():
        one.node = make_node(sessions)
        one.service, host = one.node.service, await one.node.open()
        one.door = Door(WebSocketTransport(), lambda _token: asyncio.sleep(0, host))
        await one.door.open("127.0.0.1", 0)

    async def stop():
        await one.door.close()
        await one.node.stop()

    async def is_back():
        await wait_until(lambda: "w1" in one.service.connected_nodes(), timeout=10)

    await start()
    async with Wire(one.door) as wire:
        client = await join(one.door, "w1", over=wire)
        engine = one.engine = Terrarium()
        attacher = WorkerSessionAttacher(
            engine, client, session_dir=there, worker_name="w1"
        )
        TerrariumRuntimeAdapter(engine, client, session_attacher=attacher)
        TerrariumSessionAdapter(engine, client, session_attacher=attacher)
        TerrariumNodeAdapter(engine, client)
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


async def _session_with_picture(one) -> tuple[str, Path, Path]:
    """A running session of ``w1`` with a picture: its id, its file and its mirror."""
    started = await lifecycle.start_creature(
        one.service, config=AgentConfig(name="ann"), on_node="w1"
    )
    sid = started.session_id
    creature = one.engine.get_creature(started.creatures[0]["creature_id"])
    assert (await creature.run("hello", timeout=5)).ok
    store = creature.agent.session_store
    store.write_artifact(PICTURE, b"cat!")
    mirror = one.sessions / "mirror" / f"{sid}.kohakutr"
    await wait_until(lambda: _has_picture(mirror), timeout=10, what="the mirror")
    return sid, Path(store.path), mirror


def _has_picture(session: Path) -> bool:
    return (artifacts_folder(session) / PICTURE).is_file()


@pytest.mark.parametrize("artifacts", [False, True])
async def test_the_file_of_the_worker_goes_and_its_pictures_only_with_the_tick(
    tmp_path, monkeypatch, scripted, artifacts
):
    async with _host_and_worker(tmp_path, monkeypatch) as one:
        sid, there, mirror = await _session_with_picture(one)
        about = (await one.http.get(f"/sessions/{sid}/deletion")).json()
        assert about == {
            "files": 1,
            "bytes": 4,
            "shown_elsewhere": False,
            "pearls": 0,
            "node": "w1",
            "node_away": False,
        }
        asked = {"artifacts": "true"} if artifacts else {}
        answer = await one.http.delete(f"/sessions/{sid}", params=asked)
        assert answer.status_code == 200, answer.text
        assert answer.json()["artifacts"] == ("deleted" if artifacts else "kept")
        assert (answer.json()["node"], answer.json()["node_waits"]) == ("w1", False)
        await asyncio.sleep(0.3)
        assert not there.exists() and not mirror.exists()
        assert _has_picture(there) is _has_picture(mirror) is (not artifacts)
        assert not one.engine.list_graphs()
        assert waiting_copies(one.sessions) == []


@pytest.mark.parametrize("artifacts", [False, True])
@pytest.mark.parametrize("restarted", [False, True])
async def test_a_worker_that_is_away_deletes_it_when_it_is_back(
    tmp_path, monkeypatch, scripted, artifacts, restarted
):
    """Also when the host was restarted in between; the session does not come back."""
    async with _host_and_worker(tmp_path, monkeypatch) as one:
        sid, there, mirror = await _session_with_picture(one)
        await one.leave()
        about = (await one.http.get(f"/sessions/{sid}/deletion")).json()
        assert (about["node"], about["node_away"], about["files"]) == ("w1", True, 1)
        answer = await one.http.delete(f"/sessions/{sid}?artifacts={artifacts}")
        assert answer.status_code == 200, answer.text
        assert (answer.json()["node"], answer.json()["node_waits"]) == ("w1", True)
        assert not mirror.exists() and there.exists() and _has_picture(there)
        assert one.engine.list_graphs()
        if restarted:
            await one.restart_host()
        await one.come_back()
        await wait_until(lambda: not there.exists(), timeout=10)
        await wait_until(lambda: waiting_copies(one.sessions) == [], timeout=5)
        await asyncio.sleep(0.3)
        assert not mirror.exists() and sid not in meta_for(one.service)
        assert not one.engine.list_graphs()
        assert _has_picture(there) is (not artifacts)


async def test_a_copy_sent_to_the_worker_goes_with_its_folder(tmp_path, monkeypatch):
    """The files made to resume a session on a worker are named by the session inside."""
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path))
    copies = {}
    for name, sid in (("mine", "s1"), ("other", "s2"), ("mine", "s3")):
        path = copies[sid] = tmp_path / staged_path(
            sid.ljust(32, "0"), f"{name}.kohakutr"
        )
        path.parent.mkdir(parents=True)
        store = SessionStore(str(path))
        store.init_meta(sid, "agent", "/p", "/w", ["ann"])
        store.write_artifact(PICTURE, b"cat!")
        store.close()
    service = SimpleNamespace(engine=Terrarium())
    assert await on_node.saved_files(service, session_ids=["s1", "s2"]) == {
        "files": 2,
        "bytes": 8,
    }
    await on_node.delete_saved(service, session_ids=["s1"], artifacts=True)
    await on_node.delete_saved(service, session_ids=["s2"])
    assert not copies["s1"].parent.exists()
    assert not copies["s2"].exists() and _has_picture(copies["s2"])
    assert copies["s3"].exists() and _has_picture(copies["s3"])


async def test_a_worker_keeps_the_pictures_that_a_fork_here_may_show(
    tmp_path, monkeypatch, scripted
):
    async with _host_and_worker(tmp_path, monkeypatch) as one:
        sid, there, mirror = await _session_with_picture(one)
        await lifecycle.stop_session(one.service, sid)
        one.service.mirror.release(sid)
        source = SessionStore(str(mirror))
        source.fork(str(one.sessions / "fork.kohakutr"), at_event_id=1).close()
        source.close(update_status=False)
        # Deleting the fork leaves the session of the worker alone.
        await one.http.delete("/sessions/fork?artifacts=true")
        assert there.exists() and _has_picture(there)
        source = SessionStore(str(mirror))
        source.fork(str(one.sessions / "again.kohakutr"), at_event_id=1).close()
        source.close(update_status=False)
        # The same when only the worker has the files.
        shutil.move(artifacts_folder(mirror), tmp_path / "aside")
        about = (await one.http.get(f"/sessions/{sid}/deletion")).json()
        assert (about["files"], about["shown_elsewhere"]) == (1, True)
        shutil.move(tmp_path / "aside", artifacts_folder(mirror))
        answer = await one.http.delete(f"/sessions/{sid}?artifacts=true")
        assert answer.json()["artifacts"] == "kept"
        assert not there.exists() and not mirror.exists()
        assert _has_picture(there) and _has_picture(mirror)


async def test_a_worker_that_cannot_do_it_is_asked_again(
    tmp_path, monkeypatch, scripted
):
    """Unless the session is on this computer again by then."""
    async with _host_and_worker(tmp_path, monkeypatch) as one:
        sid, there, mirror = await _session_with_picture(one)
        await lifecycle.stop_session(one.service, sid)
        one.service.mirror.release(sid)
        backup = tmp_path / "backup.kohakutr"
        shutil.copy(mirror, backup)

        async def unknown(*_args, **_options):
            raise RuntimeError("no such operation")

        with monkeypatch.context() as patch:
            patch.setattr(one.service, "node_call", unknown)
            answer = (await one.http.delete(f"/sessions/{sid}")).json()
        assert answer["node_waits"] and there.exists() and not mirror.exists()
        shutil.copy(backup, mirror)
        await delete_waiting_copies(one.service, "w1")
        assert there.exists() and mirror.exists()
        assert waiting_copies(one.sessions) == []
        # Deleted again, it goes for good.
        assert not (await one.http.delete(f"/sessions/{sid}")).json()["node_waits"]
        assert not there.exists() and not mirror.exists()


async def test_a_session_that_could_not_be_deleted_is_mirrored_on(
    tmp_path, monkeypatch, scripted
):
    async with _host_and_worker(tmp_path, monkeypatch) as one:
        sid, there, mirror = await _session_with_picture(one)
        await one.leave()

        def in_use(*_args, **_options):
            raise PermissionError("in use")

        with monkeypatch.context() as patch:
            patch.setattr(
                "kohakuterrarium.studio.persistence.deletion.delete_session_files",
                in_use,
            )
            assert (await one.http.delete(f"/sessions/{sid}")).status_code == 409
        await one.come_back()
        [creature] = one.engine.list_creatures()
        assert (await creature.run("still here", timeout=5)).ok
        await wait_until(
            lambda: len(one.service.mirror.store_for(sid).get_events("ann")) > 4
            and there.exists(),
            timeout=5,
        )
        assert waiting_copies(one.sessions) == []


def test_a_deletion_without_a_server_leaves_a_note_for_it(tmp_path):
    """Only for a session that another machine ran, under the name it has there."""
    (tmp_path / "mirror").mkdir()
    for path, node in (
        (tmp_path / "here.kohakutr", ""),
        (tmp_path / "back.kohakutr", "_host"),
        (tmp_path / "mirror" / "far.kohakutr", "w1"),
        (tmp_path / "copy.kohakutr", "w1"),
    ):
        store = SessionStore(str(path))
        store.init_meta(path.stem, "agent", "/p", "/w", ["ann"])
        if node:
            store.meta["on_node"] = node
        store.close()
    for name in ("here", "back", "copy"):
        assert delete_saved(name, tmp_path, artifacts=True).worker is None
    assert delete_saved("nobody", tmp_path).files == ()
    assert waiting_copies(tmp_path) == []
    noted = delete_saved("far", tmp_path, artifacts=True).worker
    assert waiting_copies(tmp_path, "w1") == [noted]
    assert (noted.node, noted.session_ids, noted.artifacts) == ("w1", ("far",), True)
    assert waiting_copies(tmp_path, "w2") == []
    assert delete_session_files("far", tmp_path) == []


def _in_two_formats(folder: Path, name: str, node: str) -> tuple[Path, Path]:
    """A session of ``node`` with a picture, and its file here in the new format."""
    old = folder / f"{name}.kohakutr"
    new = old.with_name(f"{old.name}.v{FORMAT_VERSION}")
    for path, version, on_node, pictures in (
        (old, OLD_FORMAT, node, ["cat"]),
        (new, FORMAT_VERSION, "_host", ["cat", "dog"]),
    ):
        store = SessionStore(path)
        store.init_meta(name, "agent", "/cfg", str(folder), ["ann"])
        store.meta["on_node"] = on_node
        store.meta["format_version"] = version
        for picture in pictures:
            store.write_artifact(f"generated_images/{picture}.png", b"cat!")
        store.close()
    return old, new


def test_a_converted_session_is_counted_and_deleted_as_one(tmp_path):
    old, new = _in_two_formats(tmp_path, "s", "w1")
    (tmp_path / "mirror").mkdir()
    PathList(tmp_path / "mirror" / SAVED_PATHS_FILE).add("s", old)
    about = describe_deletion("s", tmp_path)
    assert (about["files"], about["bytes"]) == (2, 12), "the old folder is freed too"
    assert about["node"] == "", "it went on here, so no machine has it"
    done = delete_saved("s", tmp_path, artifacts=True)
    assert {*done.files} >= {old, new} and done.artifacts == "deleted"
    assert not [*tmp_path.glob("s.*artifacts")]


async def test_a_worker_keeps_the_pictures_of_a_copy_it_converted(
    tmp_path, monkeypatch
):
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path / "config"))
    folder = (tmp_path / "config" / staged_path("1" * 32, "s.kohakutr")).parent
    folder.mkdir(parents=True)
    old, new = _in_two_formats(folder, "s", "w1")
    shutil.rmtree(artifacts_folder(old))
    async with Terrarium() as engine:
        asked = {"session_ids": ["s"], "artifacts": False}
        await on_node.delete_saved(SimpleNamespace(engine=engine), **asked)
    assert not old.exists() and not new.exists()
    assert (artifacts_folder(new) / "generated_images/dog.png").is_file()
