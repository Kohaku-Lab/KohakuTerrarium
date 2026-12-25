"""Unit tests for :mod:`kohakuterrarium.terrarium.session.precopy`."""

import asyncio
import os
import shutil
import threading
from contextlib import asynccontextmanager, closing
from pathlib import Path

import pytest
from kohakuvault.errors import IoError

from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.errors import SessionError, SessionLockedError
from kohakuterrarium.session.resume.target import SUCCESSOR_KEY
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.records.artifacts import artifacts_folder
from kohakuterrarium.studio.persistence.viewer.paths import all_session_files
from kohakuterrarium.terrarium.drive.config import DriveRuntimeConfig
from kohakuterrarium.terrarium.engine.engine import Terrarium
from kohakuterrarium.terrarium.graph import topology
from kohakuterrarium.terrarium.session import coord, precopy
from kohakuterrarium.terrarium.session.event_copy import EventCopy
from kohakuterrarium.terrarium.session.files import PARTIAL_SUFFIX
from kohakuterrarium.testing.llm import ScriptedLLM
from kohakuterrarium.utils.file import atomic
from tests.helpers.loop_witness import LoopWitness

ROWS = 600


@asynccontextmanager
async def _engine(tmp_path, *names):
    """A persisted engine whose creatures each recorded ``ROWS`` events."""
    engine = Terrarium(
        pwd=str(tmp_path),
        session_dir=str(tmp_path / "sessions"),
        drive_config=DriveRuntimeConfig(enabled=False),
    )
    async with engine:
        for name in names:
            await engine.add_creature(
                AgentConfig(name=name, system_prompt="test", tools=[]),
                llm=ScriptedLLM(["unused"]),
                io="headless",
                creature_id=name,
            )
            _store(engine, name).append_events(
                name, [_event(f"{name}-{i}") for i in range(ROWS)]
            )
        yield engine


def _event(content):
    return {"type": "text_chunk", "content": content}


def _store(engine, name):
    return engine.get_creature(name).agent.session_store


def _contents(store, name):
    return [
        e["content"] for e in store.get_events(name) if e.get("type") == "text_chunk"
    ]


def _history(name, extra=()):
    return [f"{name}-{i}" for i in range(ROWS)] + list(extra)


def _files(tmp_path):
    return {p.name for p in (tmp_path / "sessions").iterdir() if ".lock" not in p.name}


class _Hold:
    """Hold the first off-loop copy step until released."""

    def __init__(self, monkeypatch):
        self.reached = threading.Event()
        self.release = threading.Event()
        write = EventCopy._copy

        def held(copy, *args):
            if threading.current_thread() is not threading.main_thread():
                self.reached.set()
                assert self.release.wait(20)
            return write(copy, *args)

        monkeypatch.setattr(EventCopy, "_copy", held)

    async def wait(self):
        assert await asyncio.to_thread(self.reached.wait, 20)


async def _change(engine, operation):
    if operation == "merge":
        return await engine.connect("alice", "bob", channel="bridge")
    return await engine.disconnect("alice", "bob")


@pytest.mark.parametrize("operation", ["merge", "split"])
async def test_events_recorded_during_the_copy_are_kept_once(
    tmp_path, monkeypatch, operation
):
    async with _engine(tmp_path, "alice", "bob") as engine:
        if operation == "split":
            await engine.connect("alice", "bob", channel="bridge")
        witness = LoopWitness(asyncio.get_running_loop())
        on_loop = []
        write = EventCopy._copy

        def observed(copy, *args):
            if threading.current_thread() is threading.main_thread():
                on_loop.append(len(args[-1]))
            else:
                witness.observe()
            return write(copy, *args)

        monkeypatch.setattr(EventCopy, "_copy", observed)
        sources = {_store(engine, name) for name in ("alice", "bob")}
        change = asyncio.create_task(_change(engine, operation))
        live = {"alice": [], "bob": []}
        while not change.done():
            for name, written in live.items():
                written.append(f"live-{name}-{len(written)}")
                _store(engine, name).append_event(
                    name, "text_chunk", {"content": written[-1]}
                )
            await asyncio.sleep(0.002)
        result = await change
        assert result.delta_kind == operation

        assert witness.never_blocked
        # The rest was copied ahead; the loop only adds the tail.
        assert sum(on_loop) < ROWS / 4
        for name, written in live.items():
            assert len(written) > 3
            store = _store(engine, name)
            assert _contents(store, name) == _history(name, written)
            ids = [e["event_id"] for e in store.get_events(name)]
            assert len(set(ids)) == len(ids)
        for source in sources - set(engine._session_stores.values()):
            assert source._closed
            retired = SessionStore(source.path, read_only=True)
            try:
                for name, written in live.items():
                    kept = _contents(retired, name)
                    assert kept == _history(name, written)[: len(kept)]
                assert retired.meta["status"] == "completed"
                assert retired.meta[SUCCESSOR_KEY]["targets"]
            finally:
                retired.close()
        assert not any(name.endswith(PARTIAL_SUFFIX) for name in _files(tmp_path))


async def test_a_second_change_waits_and_then_sees_the_first(tmp_path, monkeypatch):
    async with _engine(tmp_path, "alice", "bob", "carol") as engine:
        hold = _Hold(monkeypatch)
        first = asyncio.create_task(engine.connect("alice", "bob", channel="ab"))
        await hold.wait()
        second = asyncio.create_task(engine.connect("bob", "carol", channel="bc"))
        await asyncio.sleep(0.05)
        assert len(engine.list_graphs()) == 3
        hold.release.set()
        await asyncio.gather(first, second)
        [graph] = engine.list_graphs()
        assert graph.creature_ids == {"alice", "bob", "carol"}
        for name in graph.creature_ids:
            assert _contents(_store(engine, name), name) == _history(name)


async def test_a_member_added_during_the_copy_joins_the_merged_graph(
    tmp_path, monkeypatch
):
    async with _engine(tmp_path, "alice", "bob") as engine:
        hold = _Hold(monkeypatch)
        merge = asyncio.create_task(engine.connect("alice", "bob", channel="ab"))
        await hold.wait()
        await engine.add_creature(
            AgentConfig(name="carol", system_prompt="test", tools=[]),
            llm=ScriptedLLM(["unused"]),
            io="headless",
            creature_id="carol",
            graph=engine.get_creature("bob").graph_id,
            parent_creature_id="bob",
        )
        _store(engine, "carol").append_event("carol", "text_chunk", {"content": "hi"})
        hold.release.set()
        await merge
        [graph] = engine.list_graphs()
        assert graph.creature_ids == {"alice", "bob", "carol"}
        assert _contents(_store(engine, "carol"), "carol") == ["hi"]
        assert set(_store(engine, "alice").meta["agents"]) == graph.creature_ids


async def test_an_endpoint_removed_during_the_copy_refuses_the_merge(
    tmp_path, monkeypatch
):
    async with _engine(tmp_path, "alice", "bob") as engine:
        before, store = _files(tmp_path), _store(engine, "alice")
        hold = _Hold(monkeypatch)
        merge = asyncio.create_task(engine.connect("alice", "bob", channel="ab"))
        await hold.wait()
        bob = _store(engine, "bob").path
        await engine.remove_creature("bob")
        hold.release.set()
        with pytest.raises(KeyError, match="bob"):
            await merge
        # Its session is closed once nothing reads it.
        with closing(SessionStore(bob, writer_lock=True)) as ended:
            assert ended.meta["status"] == "paused"
        assert _store(engine, "alice") is store and not store._closed
        assert _files(tmp_path) <= before


@pytest.mark.parametrize("in_place", [False, True])
@pytest.mark.parametrize("ending", ["cancelled", "failed"])
async def test_an_unfinished_copy_changes_nothing_and_can_be_repeated(
    tmp_path, monkeypatch, ending, in_place
):
    async with _engine(tmp_path, "alice", "bob") as engine:
        if in_place:
            # The kept graph's store is already the file a merge writes to.
            await engine.connect("alice", "bob", channel="ab")
            await engine.disconnect("alice", "bob")
        graphs = {name: engine.get_creature(name).graph_id for name in ("alice", "bob")}
        stores = {name: _store(engine, name) for name in graphs}
        before = _files(tmp_path)
        with monkeypatch.context() as patch:
            hold = _Hold(patch)
            change = asyncio.create_task(engine.connect("alice", "bob", channel="ab"))
            await hold.wait()
            if ending == "cancelled":
                change.cancel()
                expected = asyncio.CancelledError
            else:
                patch.setattr(EventCopy, "_copy", _broken_disk)
                expected = OSError
            hold.release.set()
            with pytest.raises(expected):
                await change
        for name, store in stores.items():
            assert engine.get_creature(name).graph_id == graphs[name]
            assert _store(engine, name) is store and not store._closed
            assert SUCCESSOR_KEY not in store.meta
            store.append_event(name, "text_chunk", {"content": "after"})
        assert _files(tmp_path) <= before

        await engine.connect("alice", "bob", channel="ab")
        for name in graphs:
            assert _contents(_store(engine, name), name) == _history(name, ["after"])


def _broken_disk(*_args):
    raise OSError("disk full")


async def test_shutdown_ends_a_running_copy_and_keeps_both_sources(
    tmp_path, monkeypatch
):
    async with _engine(tmp_path, "alice", "bob") as engine:
        before = _files(tmp_path)
        stores = [_store(engine, name) for name in ("alice", "bob")]
        hold = _Hold(monkeypatch)
        merge = asyncio.create_task(engine.connect("alice", "bob", channel="ab"))
        await hold.wait()
        shutdown = asyncio.create_task(engine.shutdown())
        await asyncio.sleep(0.05)
        hold.release.set()
        with pytest.raises(SessionError, match="shut down"):
            await merge
        await shutdown
        assert all(store._closed for store in stores)
        assert _files(tmp_path) <= before
        for name, store in zip(("alice", "bob"), stores):
            saved = SessionStore(store.path, read_only=True)
            try:
                assert _contents(saved, name) == _history(name)
                assert saved.meta["status"] == "paused"
            finally:
                saved.close()


async def test_a_crash_during_the_copy_leaves_only_the_sources_as_sessions(
    tmp_path, monkeypatch
):
    async with _engine(tmp_path, "alice", "bob") as engine:
        sources = {_store(engine, name).path: name for name in ("alice", "bob")}
        for path in sources:
            engine_store = next(
                s for s in engine._session_stores.values() if s.path == path
            )
            engine_store.checkpoint()
        hold = _Hold(monkeypatch)
        merge = asyncio.create_task(engine.connect("alice", "bob", channel="ab"))
        await hold.wait()
        crashed = tmp_path / "crashed"
        crashed.mkdir()
        # What a killed process leaves: every file except the shared-memory index.
        for item in (tmp_path / "sessions").iterdir():
            if not item.name.endswith(("-shm", ".lock")):
                shutil.copy(item, crashed / item.name)
        hold.release.set()
        await merge

        assert any(PARTIAL_SUFFIX in item.name for item in crashed.iterdir())
        listed = all_session_files(crashed)
        assert {p.name for p in listed} == {os.path.basename(p) for p in sources}
        for path, name in sources.items():
            saved = SessionStore(crashed / os.path.basename(path))
            try:
                assert _contents(saved, name) == _history(name)
                assert SUCCESSOR_KEY not in saved.meta
            finally:
                saved.close()


async def test_a_file_that_cannot_be_renamed_is_copied_during_the_change(
    tmp_path, monkeypatch
):
    async with _engine(tmp_path, "alice", "bob") as engine:

        def held(*_args):
            raise PermissionError("file is in use")

        monkeypatch.setattr(atomic, "PATIENCE_SECONDS", 0)
        monkeypatch.setattr(atomic.os, "replace", held)
        await engine.connect("alice", "bob", channel="ab")
        for name in ("alice", "bob"):
            assert _contents(_store(engine, name), name) == _history(name)
        assert not any(name.endswith(PARTIAL_SUFFIX) for name in _files(tmp_path))


class _Unwritable:
    """A value the store cannot write."""

    def __reduce__(self):
        raise OSError("disk is full")


def _refused(path):
    """Whether ``path`` is held against another writer."""
    try:
        SessionStore(path, writer_lock=True).close(update_status=False)
    except SessionLockedError:
        return True
    return False


@pytest.mark.parametrize("operation", ["merge", "split"])
@pytest.mark.parametrize("prepared", [True, False])
async def test_a_changed_graph_holds_its_file_against_other_writers(
    tmp_path, monkeypatch, operation, prepared
):
    async with _engine(tmp_path, "alice", "bob") as engine:
        if operation == "split":
            await engine.connect("alice", "bob", channel="bridge")
        if not prepared:

            def held(*_args):
                raise PermissionError("file is in use")

            monkeypatch.setattr(atomic, "PATIENCE_SECONDS", 0)
            monkeypatch.setattr(atomic.os, "replace", held)
        await _change(engine, operation)
        paths = {_store(engine, name).path for name in ("alice", "bob")}
        assert len(paths) == (1 if operation == "merge" else 2)
        assert all(map(_refused, paths))
        if operation == "merge":
            replaced = {
                str(p) for p in all_session_files(tmp_path / "sessions")
            } - paths
            assert replaced and not any(map(_refused, replaced))
        assert not list((tmp_path / "sessions").glob(f"*{PARTIAL_SUFFIX}*"))
    assert not any(map(_refused, paths))


async def test_a_finished_copy_is_held_until_the_change_takes_or_drops_it(tmp_path):
    async with _engine(tmp_path, "alice", "bob") as engine:
        before = _files(tmp_path)
        ids = [engine.get_creature(name).graph_id for name in ("alice", "bob")]
        async with precopy.topology_change(
            engine,
            ids,
            lambda state: topology.connect(state, "alice", "bob", channel="ab")[1],
        ):
            [copied] = engine._prepared_copies.fresh
            assert copied.path.exists() and _refused(copied.path)
        # The body did not apply the change, so its copy is gone.
        assert _files(tmp_path) == before
        assert not _refused(copied.path)


@pytest.mark.parametrize("operation", ["merge", "split"])
def test_a_failed_copy_releases_and_removes_the_new_files(
    tmp_path, monkeypatch, operation
):
    source = SessionStore(tmp_path / "source.kohakutr", writer_lock=True)
    source.init_meta("source", "agent", "/cfg", str(tmp_path), ["alice"])
    source.append_event("alice", "text_chunk", {"content": "kept"})
    targets = [tmp_path / "one.kohakutr", tmp_path / "two.kohakutr"]
    copy, calls = coord._copy_session, []

    def broken(*args, **kwargs):
        calls.append(args)
        if operation == "merge" or len(calls) == 2:
            raise OSError("disk is full")
        return copy(*args, **kwargs)

    monkeypatch.setattr(coord, "_copy_session", broken)
    try:
        with pytest.raises(OSError, match="disk is full"):
            if operation == "merge":
                coord.merge_session_stores([source], targets[0])
            else:
                coord.split_session_store(source, targets)
        assert _contents(source, "alice") == ["kept"]
        assert not any(path.exists() for path in targets)
        assert not any(map(_refused, targets))
    finally:
        source.close(update_status=False)


async def test_a_merge_that_fails_after_its_copy_drops_the_merged_file(
    tmp_path, monkeypatch
):
    async with _engine(tmp_path, "alice", "bob") as engine:
        before = _files(tmp_path)

        def broken(*_args):
            raise OSError("disk is full")

        monkeypatch.setattr(coord, "_refresh_graph_meta", broken)
        with pytest.raises(OSError, match="disk is full"):
            await engine.connect("alice", "bob", channel="ab")
        assert _files(tmp_path) == before
        for name in ("alice", "bob"):
            assert _contents(_store(engine, name), name) == _history(name)


def test_a_copy_that_cannot_be_marked_is_not_left_locked(tmp_path, monkeypatch):
    path = tmp_path / "new.kohakutr"
    monkeypatch.setattr(precopy, "FORMAT_VERSION", _Unwritable())
    with pytest.raises(IoError, match="disk is full"):
        precopy.new_store(path)
    assert not _refused(path)


async def test_a_copy_leaves_the_artifacts_of_an_upgraded_session_alone(tmp_path):
    async with _engine(tmp_path, "alice", "bob") as engine:
        graph_id = engine.get_creature("alice").graph_id
        # ``<graph>.kohakutr.v2`` keeps its artifacts under this folder name.
        upgraded = tmp_path / "sessions" / f"{graph_id}.kohakutr.v2"
        artifact = artifacts_folder(upgraded) / "image.png"
        artifact.parent.mkdir()
        artifact.write_bytes(b"png")
        await engine.connect("alice", "bob", channel="ab")
        assert Path(_store(engine, "alice").path).stem == graph_id
        assert artifact.read_bytes() == b"png"
