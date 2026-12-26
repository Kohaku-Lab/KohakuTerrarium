"""The conversations of a worker's sub-agents reach the controller behind all else."""

import asyncio
import base64
import hashlib
import os
import pickle
from contextlib import closing

import pytest

from kohakuterrarium.laboratory._internal.client import RequestFailedError
from kohakuterrarium.llm.media.stored import artifacts_folder
from kohakuterrarium.machines.answers._worker_session import WorkerSessionAttacher
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.sync import NAMESPACE, SessionMirrorWriter
from kohakuterrarium.studio.persistence.artifacts.use import count_files
from kohakuterrarium.studio.persistence.deletion import delete_saved
from kohakuterrarium.terrarium import Terrarium
from kohakuterrarium.terrarium.session.record_copy import RecordCopy
from tests.helpers.machines.lab_sockets import Wire, join, laboratory
from tests.helpers.waiting import wait_until
from tests.unit.laboratory.connection.test_artifacts import running

pytestmark = pytest.mark.timeout(60)


def talk(size: int, said: str = "é") -> list[dict]:
    """What a sub-agent said, in the form a session keeps; no line makes it shorter."""
    content = said + base64.b64encode(os.urandom(size)).decode()
    return [{"role": "assistant", "content": content}]


def run(number: int, **meta) -> dict:
    return {"parent": "alice", "name": "explore", "run": number, "meta": meta}


@pytest.fixture
def at_host(tmp_path):
    """Reads the controller's copy of a session."""

    def read(what, session="s1"):
        path = tmp_path / "mirror" / f"{session}.kohakutr"
        if not path.exists():
            return None
        store = SessionStore.open_readonly(path)
        try:
            return what(store)
        finally:
            store.close(update_status=False)

    return read


def runs_of(store: SessionStore) -> dict[int, tuple]:
    """Per number, the metadata without the time and the conversation of each run."""
    found = {}
    for row in store.list_subagent_runs():
        said = store.load_subagent_conversation("alice", "explore", row["run"])
        found[row["run"]] = ({**row["meta"], "ts": None, "line": None}, said)
    return found


async def test_a_run_is_kept_once_it_ended_and_again_when_it_changed(tmp_path, at_host):
    async with laboratory("w1") as (host, worker):
        mirror = SessionMirrorWriter(host, tmp_path / "mirror")
        async with running(tmp_path, worker) as (store, _):
            store.save_subagent(**run(0, status="running"), messages=talk(1))
            store.save_subagent(**run(1, job_id="j1"), messages=talk(1_000_000))
            await wait_until(lambda: at_host(runs_of) == {1: runs_of(store)[1]})
            store.save_subagent(**run(0, status="done"), messages=talk(2))
            await wait_until(lambda: at_host(runs_of) == runs_of(store))
            titled = store.load_subagent_meta("alice", "explore", 0) | {"title": "Two"}
            store.save_subagent("alice", "explore", 0, titled)
            await wait_until(lambda: at_host(runs_of) == runs_of(store))
            assert at_host(runs_of)[0][0]["title"] == "Two"
        mirror.close()
    assert not list((tmp_path / "mirror").rglob("*incoming*"))


async def test_a_run_goes_on_where_the_line_broke_and_lets_a_message_pass(
    tmp_path, at_host
):
    text = talk(2_000_000)
    size = len(text[0]["content"])
    async with laboratory() as (host,), Wire(host) as wire:
        mirror = SessionMirrorWriter(host, tmp_path / "mirror")
        wire.pace = (65536, 0.02)
        worker = await join(host, "w1", over=wire)
        async with running(tmp_path, worker) as (store, _):
            store.save_subagent(**run(0), messages=text)
            await wait_until(lambda: wire.carried > size / 2, timeout=20)
            store.append_event("alice", "user_message", {"content": "meanwhile"})
            await wait_until(lambda: at_host(lambda s: s.event_ends()) == {"alice": 1})
            assert at_host(runs_of) == {} and wire.carried < size
            wire.cut()
            wire.repair()
            await wait_until(lambda: at_host(runs_of) == runs_of(store), timeout=30)
            # From the start again would be another half of it.
            assert wire.carried < size * 1.4
        await worker.stop()
        mirror.close()


async def test_the_records_of_every_session_go_before_the_runs_of_any(
    tmp_path, at_host
):
    """Two sessions ended while the controller was away; both are told of at once."""
    async with laboratory() as (host,), Wire(host) as wire:
        mirror = SessionMirrorWriter(host, tmp_path / "mirror")
        worker = await join(host, "w1", over=wire)
        async with running(tmp_path, worker, name="w1") as (one, attacher):
            two = SessionStore(tmp_path / "w1" / "s2.kohakutr")
            two.init_meta("s2", "agent", "/c", "/w", ["alice"])
            attacher._engine._session_stores["s2"] = two
            for name in ("s1", "s2"):
                copy = tmp_path / "mirror" / f"{name}.kohakutr"
                await wait_until(copy.exists)
            wire.go_dead()
            for store in (one, two):
                store.save_subagent(**run(0), messages=talk(1_500_000))
                store.append_event("alice", "user_message", {"content": "last"})
            await attacher.finish(0.2)
            two.close()
        wire.cut_at_worker()
        wire.pace = (65536, 0.02)
        before = worker.link
        wire.repair()
        await wait_until(lambda: worker.link > before)
        again = WorkerSessionAttacher(
            Terrarium(), worker, session_dir=tmp_path / "w1", worker_name="w1"
        )
        again.catch_up()

        def ends(session):
            return at_host(lambda store: store.event_ends(), session)

        await wait_until(lambda: ends("s1") == ends("s2") == {"alice": 1}, timeout=20)
        assert not (at_host(runs_of) and at_host(runs_of, "s2"))
        await wait_until(
            lambda: at_host(runs_of) and at_host(runs_of, "s2"), timeout=40
        )
        again.close_all()
        await worker.stop()
        mirror.close()


async def test_runs_from_before_the_update_follow_from_every_file_of_a_session(
    tmp_path, at_host, monkeypatch
):
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path / "config"))
    staged = tmp_path / "config" / "resume" / "token" / "s1.kohakutr"
    ended = tmp_path / "w1" / "s1.kohakutr"
    said = {staged: [talk(1), talk(1)], ended: [talk(1)]}
    for path, texts in said.items():
        path.parent.mkdir(parents=True)
        with closing(SessionStore(path)) as store:
            store.init_meta("s1", "agent", "/c", "/w", ["alice"])
            for number, text in enumerate(texts):
                store.save_subagent(**run(number), messages=text)
    mirrored = tmp_path / "mirror" / "s1.kohakutr"
    mirrored.parent.mkdir()
    with closing(SessionStore(mirrored)) as store:
        store.init_meta("s1", "agent", "/c", "/w", ["alice"])
        store.meta["on_node"] = "w1"
    async with laboratory("w1") as (host, worker):
        mirror = SessionMirrorWriter(host, tmp_path / "mirror")
        attacher = WorkerSessionAttacher(
            Terrarium(), worker, session_dir=tmp_path / "w1", worker_name="w1"
        )
        attacher.catch_up()
        await wait_until(lambda: len(at_host(runs_of)) == 2)
        # The newest file says what a number means that two of them have.
        kept = [text for _, text in at_host(runs_of).values()]
        assert kept == [said[ended][0], said[staged][1]]
        attacher.close_all()
        mirror.close()


async def test_older_runs_stay_when_their_session_is_deleted_meanwhile(
    tmp_path, at_host, monkeypatch
):
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path / "config"))
    for name, size in (("s2", 10), ("s1", 2_000_000)):
        for folder in ("w1", "mirror"):
            path = tmp_path / folder / f"{name}.kohakutr"
            path.parent.mkdir(exist_ok=True)
            with closing(SessionStore(path)) as store:
                store.init_meta(name, "agent", "/c", "/w", ["alice"])
                if folder == "mirror":
                    store.meta["on_node"] = "w1"
                else:
                    store.save_subagent(**run(0), messages=talk(size))
    os.utime(tmp_path / "w1" / "s2.kohakutr", (1, 1))
    async with laboratory() as (host,), Wire(host) as wire:
        mirror = SessionMirrorWriter(host, tmp_path / "mirror")
        worker = await join(host, "w1", over=wire)
        attacher = WorkerSessionAttacher(
            Terrarium(), worker, session_dir=tmp_path / "w1", worker_name="w1"
        )
        wire.pace = (65536, 0.02)
        attacher.catch_up()
        await wait_until(lambda: wire.carried > 200_000)
        async with attacher.deleting("s1"):
            (tmp_path / "w1" / "s1.kohakutr").unlink()
        await wait_until(lambda: at_host(runs_of, "s2"), timeout=20)
        assert at_host(runs_of) == {}
        attacher.close_all()
        await worker.stop()
        mirror.close()


async def test_what_is_added_to_an_ended_session_waits_for_no_run(tmp_path, at_host):
    async with laboratory() as (host,), Wire(host) as wire:
        mirror = SessionMirrorWriter(host, tmp_path / "mirror")
        worker = await join(host, "w1", over=wire)
        async with running(tmp_path, worker, name="w1") as (store, attacher):
            await wait_until((tmp_path / "mirror" / "s1.kohakutr").exists)
            wire.pace = (65536, 0.02)
            store.save_subagent(**run(0), messages=talk(2_000_000))
            attacher.end_graph("s1")
            del attacher._engine._session_stores["s1"]
            store.close()
            await attacher.records_sent("s1")
            path = tmp_path / "w1" / "s1.kohakutr"
            with closing(SessionStore(path)) as again:
                again.append_event("alice", "user_message", {"content": "added"})
            attacher.send_added("s1", path)
            await wait_until(lambda: at_host(lambda s: s.event_ends()) == {"alice": 1})
            assert at_host(runs_of) == {}
            await wait_until(lambda: at_host(runs_of), timeout=30)
        await worker.stop()
        mirror.close()


@pytest.mark.parametrize(
    ("sender", "text", "changed"),
    [
        ("w2", b"[]", {}),
        ("w1", b"[]", {}),
        ("w1", b'{"line": "j", "rows": [["1", {}]]}', {}),
        ("w1", b'{"line": "j", "rows": [[1, "x"]]}', {}),
        ("w1", pickle.dumps("x"), {}),
        ("w1", b"\x89K\x01\x06\x00\x00\x00\x00VKx", {}),
        ("w1", b"[]", {"sha256": "0" * 64}),
        ("w1", b"[]", {"sha256": "../../out"}),
        ("w1", b"[]", {"run": ["alice", "explore", "0:meta"]}),
    ],
    ids=[
        "another worker",
        "no rows",
        "no number",
        "no row",
        "pickled",
        "packed",
        "other content",
        "a path",
        "a key",
    ],
)
async def test_nothing_but_the_talk_of_its_own_session_is_kept(
    tmp_path, at_host, sender, text, changed
):
    async with laboratory("w1", "w2") as (host, *workers):
        mirror = SessionMirrorWriter(host, tmp_path / "mirror")
        async with running(tmp_path, workers[0]):
            await wait_until((tmp_path / "mirror" / "s1.kohakutr").exists)
            body = {
                "session_id": "s1",
                "run": ["alice", "explore", 0],
                "size": len(text),
                "sha256": hashlib.sha256(text).hexdigest(),
                "offset": 0,
                "data": base64.b64encode(text).decode(),
                "meta": {"ts": 1.0},
                **changed,
            }
            node = workers[sender == "w2"]
            try:
                answer = await node.request(
                    to_node="_host", namespace=NAMESPACE, type="run_piece", body=body
                )
                assert answer["kept"] is False
            except RequestFailedError:
                pass
            assert at_host(runs_of) == {}
            assert not list(tmp_path.rglob("out*"))
        mirror.close()


async def test_half_a_run_is_no_file_of_the_session_and_goes_with_it(tmp_path, at_host):
    """Neither a fork nor a merged session takes it along, and it is not counted.

    Deleting the session leaves nothing of it, and its worker does not bring it back.
    """
    async with laboratory() as (host,), Wire(host) as wire:
        mirror = SessionMirrorWriter(host, tmp_path / "mirror")
        worker = await join(host, "w1", over=wire)
        async with running(tmp_path, worker) as (store, _):
            store.save_subagent(**run(0), messages=talk(10))
            await wait_until(lambda: at_host(runs_of) == runs_of(store))
            store.append_event("alice", "user_message", {"content": "hi"})
            await wait_until(lambda: at_host(lambda s: s.event_ends()) == {"alice": 1})
            wire.pace = (65536, 0.02)
            store.save_subagent(**run(1), messages=talk(2_000_000))
            half = tmp_path / "mirror"
            await wait_until(lambda: list(half.rglob("*incoming*/*")), timeout=20)
            wire.go_dead()
            whole = runs_of(store)[0]
            copy, into = mirror.store_for("s1"), tmp_path / "others"
            into.mkdir()
            assert count_files([half / "s1.kohakutr"]) == (0, 0)
            with (
                closing(copy.fork(str(into / "fork.kohakutr"), at_event_id=1)) as fork,
                closing(SessionStore(into / "merged.kohakutr")) as merged,
            ):
                RecordCopy(copy, merged).finish(["alice"], {}, duplicate=True)
                assert runs_of(fork) == runs_of(merged) == {0: whole}
            for name in ("fork", "merged"):
                folder = artifacts_folder(into / f"{name}.kohakutr")
                assert not [path for path in folder.rglob("*") if path.is_file()]

            mirror.drop(["s1"])
            deleted = await asyncio.to_thread(delete_saved, "s1", tmp_path)
            assert deleted.files and deleted.artifacts == "none"
            before = worker.link
            wire.cut_at_worker()
            wire.pace = (65536, 0.0)
            wire.repair()
            await wait_until(lambda: worker.link > before)
            store.save_subagent(**run(2), messages=talk(10))
        await worker.stop()
        assert not [path for path in half.rglob("s1*/**/*") if path.is_file()]
        assert not (half / "s1.kohakutr").exists()
        mirror.close()
