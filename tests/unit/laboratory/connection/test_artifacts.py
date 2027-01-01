"""The pictures and other artifacts of a worker's session are kept at the controller too."""

import asyncio
import os
from contextlib import asynccontextmanager
from pathlib import Path

import pytest

from kohakuterrarium.laboratory._internal.client import RequestFailedError
from kohakuterrarium.machines.answers._worker_session import WorkerSessionAttacher
from kohakuterrarium.session.artifact_sync.names import INCOMING_FOLDER
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.sync import NAMESPACE, SessionMirrorWriter
from kohakuterrarium.terrarium import Terrarium
from kohakuterrarium.utils.file.atomic import open_to_read
from tests.helpers.machines.lab_sockets import Wire, join, laboratory
from tests.helpers.waiting import wait_until

pytestmark = pytest.mark.timeout(60)


def files_of(folder: Path) -> dict[str, bytes]:
    """Every finished file below ``folder`` by its relative name."""

    def read(path: Path) -> bytes:
        with open_to_read(path) as file:
            return file.read()

    return {
        path.relative_to(folder).as_posix(): read(path)
        for path in folder.rglob("*")
        if INCOMING_FOLDER not in path.parts and path.is_file()
    }


@asynccontextmanager
async def running(tmp_path, worker, *, session="s1", name=""):
    """A session of ``worker`` that is mirrored; yields its store and attacher."""
    engine = Terrarium()
    folder = tmp_path / worker.client_id
    attacher = WorkerSessionAttacher(
        engine, worker, session_dir=folder, worker_name=name
    )
    store = SessionStore(str(folder / f"{session}.kohakutr"))
    if "session_id" not in store.meta:
        store.init_meta(session, "agent", "/c", "/w", ["alice"])
    engine._session_stores[session] = store
    try:
        yield store, attacher
    finally:
        attacher.close_all()
        store.close()
        await engine.shutdown()


@pytest.fixture
def copies(tmp_path):
    return tmp_path / "mirror" / "s1.artifacts"


async def test_every_artifact_reaches_the_controller(tmp_path, copies):
    early = tmp_path / "w1" / "s1.artifacts" / "tool images"
    early.mkdir(parents=True)
    (early / "already there.png").write_bytes(b"early")
    large = os.urandom(3_000_000)
    async with laboratory("w1") as (host, worker):
        mirror = SessionMirrorWriter(host, tmp_path / "mirror")
        async with running(tmp_path, worker) as (store, _):
            store.write_artifact("video/large.mp4", large)
            store.write_artifact("empty.txt", b"")
            store.write_artifact("apps/widgets/a.json", b"one")
            await wait_until(lambda: files_of(copies) == files_of(store.artifacts_dir))
            assert files_of(copies)["video/large.mp4"] == large
            store.write_artifact("apps/widgets/a.json", b"two")
            await wait_until(lambda: files_of(copies)["apps/widgets/a.json"] == b"two")
        mirror.close()


async def test_a_file_cut_off_on_the_way_is_never_seen_and_comes_again(
    tmp_path, copies
):
    large = os.urandom(4_000_000)
    async with laboratory() as (host,), Wire(host) as wire:
        mirror = SessionMirrorWriter(host, tmp_path / "mirror")
        wire.pace = (65536, 0.02)
        worker = await join(host, "w1", over=wire)
        async with running(tmp_path, worker) as (store, _):
            store.write_artifact("large.bin", large)
            await wait_until(lambda: list(copies.rglob("*")))
            await asyncio.sleep(0.3)
            wire.cut()
            assert not (copies / "large.bin").exists()
            wire.pace = (65536, 0.0)
            wire.repair()
            await wait_until(
                lambda: files_of(copies) == {"large.bin": large}, timeout=20
            )
        await worker.stop()
        mirror.close()


async def test_a_file_that_changes_on_the_way_is_never_kept_half_old(tmp_path, copies):
    old, new = os.urandom(3_000_000), os.urandom(3_000_000)
    async with laboratory() as (host,), Wire(host) as wire:
        mirror = SessionMirrorWriter(host, tmp_path / "mirror")
        wire.pace = (65536, 0.02)
        worker = await join(host, "w1", over=wire)
        async with running(tmp_path, worker) as (store, _):
            path = store.write_artifact("large.bin", old)
            await wait_until(lambda: list(copies.rglob("*")))
            await asyncio.sleep(0.2)
            path.write_bytes(new)
            await wait_until((copies / "large.bin").exists, timeout=20)
            assert (copies / "large.bin").read_bytes() == new
        await worker.stop()
        mirror.close()


async def test_a_session_that_ended_while_the_controller_was_away_follows(
    tmp_path, copies
):
    async with laboratory() as (host,), Wire(host) as wire:
        mirror = SessionMirrorWriter(host, tmp_path / "mirror")
        worker = await join(host, "w1", over=wire)
        async with running(tmp_path, worker, name="w1") as (store, attacher):
            await wait_until(lambda: (tmp_path / "mirror" / "s1.kohakutr").exists())
            wire.go_dead()
            store.write_artifact("last.png", b"last")
            await attacher.finish(0.2)
        assert not copies.exists()
        before = worker.link
        wire.cut_at_worker()
        wire.repair()
        await wait_until(lambda: worker.link > before)
        again = WorkerSessionAttacher(
            Terrarium(), worker, session_dir=tmp_path / "w1", worker_name="w1"
        )
        again.catch_up()
        await wait_until(lambda: files_of(copies) == {"last.png": b"last"}, timeout=20)
        await wait_until(lambda: not again._listed.items())
        again.close_all()
        await worker.stop()
        mirror.close()


async def test_what_was_not_taken_once_is_given_before_a_worker_ends_for_good(
    tmp_path, copies, caplog
):
    """Else the user is told that not all came over, and nothing more is done for it."""
    async with laboratory("w1") as (host, worker):
        mirror = SessionMirrorWriter(host, tmp_path / "mirror")
        async with running(tmp_path, worker, name="w1") as (store, attacher):
            attacher.catch_up()
            await wait_until(lambda: (tmp_path / "mirror" / "s1.kohakutr").exists())
            # The controller cannot keep the file now.
            copies.write_bytes(b"in the way")
            store.write_artifact("a.txt", b"one")
            given_up = lambda times: times <= sum(
                getattr(one, "artifact", "") == "a.txt" and one.levelname == "WARNING"
                for one in caplog.records
            )
            await wait_until(lambda: given_up(1))
            attacher.end_graph("s1")
            del attacher._engine._session_stores["s1"]
            await wait_until(lambda: given_up(2))
            copies.unlink()
            assert await attacher.hand_over(20)
            assert files_of(copies) == {"a.txt": b"one"}
        mirror.close()


async def test_a_worker_writes_only_to_its_own_sessions_and_nowhere_else(
    tmp_path, copies
):
    async with laboratory("w1", "w2") as (host, w1, w2):
        mirror = SessionMirrorWriter(host, tmp_path / "mirror")

        async def send(node, name, data="eA=="):
            about = {
                "session_id": "s1",
                "name": name,
                "transfer": "t",
                "state": [1, 1000],
            }
            for type_, more in (
                ("artifact_piece", {"offset": 0, "data": data}),
                ("artifact_end", {"whole": True}),
            ):
                answer = await node.request(
                    to_node="_host",
                    namespace=NAMESPACE,
                    type=type_,
                    body={**about, **more},
                )
            return answer["kept"]

        async with running(tmp_path, w1):
            await wait_until(lambda: (tmp_path / "mirror" / "s1.kohakutr").exists())
            assert not await send(w2, "mine.png")
            for name in ("../s2.kohakutr", str(tmp_path / "out.txt"), ""):
                assert not await send(w1, name)
            assert await send(w1, "ok.png")
            with pytest.raises(RequestFailedError):
                await send(w1, "bad.png", "not base64")
            assert {path.name for path in tmp_path.rglob("*.png")} == {"ok.png"}
            assert not (tmp_path / "out.txt").exists()
            assert not (tmp_path / "mirror" / "s2.kohakutr").exists()
        mirror.close()


async def test_a_withdrawn_session_takes_its_artifacts_along(tmp_path, copies):
    async with laboratory("w1") as (host, worker):
        mirror = SessionMirrorWriter(host, tmp_path / "mirror")
        async with running(tmp_path, worker) as (store, attacher):
            store.write_artifact("a.png", b"a")
            await wait_until(lambda: files_of(copies) == {"a.png": b"a"})
            await attacher.withdraw("s1", ["alice"])
            await wait_until(lambda: not copies.exists())
            assert not (tmp_path / "mirror" / "s1.kohakutr").exists()
        mirror.close()
