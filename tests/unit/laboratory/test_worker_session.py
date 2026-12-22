"""Unit tests for :mod:`kohakuterrarium.laboratory.adapters._worker_session`."""

import asyncio
import contextlib
import os
import threading
import time
from pathlib import Path

import pytest

from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.laboratory.adapters import _worker_session
from kohakuterrarium.laboratory.adapters._worker_session import (
    DEFAULT_WORKER_SESSION_DIR,
    WorkerSessionAttacher,
)
from kohakuterrarium.laboratory.adapters.terrarium.runtime import (
    TerrariumRuntimeAdapter,
)
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.terrarium import Terrarium
from kohakuterrarium.terrarium.creature.host import Creature
from kohakuterrarium.terrarium.session.files import partial_path
from kohakuterrarium.testing.llm import ScriptedLLM
from tests.helpers.loop_witness import LoopWitness


class _FakeAgent:
    def __init__(self):
        self.attached = []

    def attach_session_store(self, store):
        self.attached.append(store)


class _FakeCreature:
    def __init__(self, cid="c1", gid="g1"):
        self.creature_id = cid
        self.graph_id = gid
        self.agent = _FakeAgent()


class _FakeEngine:
    def __init__(self, creatures=None):
        self._creatures = creatures or {}
        self._session_stores = {}

    def get_creature(self, cid):
        if cid not in self._creatures:
            raise KeyError(cid)
        return self._creatures[cid]


class _FakeNotifier:
    """Stand-in for LabNotifier — SessionEventTee only calls .notify()."""

    def __init__(self):
        self.notified = []

    def notify(self, *args, **kw):
        self.notified.append((args, kw))


@pytest.fixture
def _attacher(tmp_path):
    engine = _FakeEngine()
    return WorkerSessionAttacher(engine, _FakeNotifier(), session_dir=tmp_path)


class TestConstructor:
    async def test_default_session_dir(self, tmp_path, monkeypatch):
        # Patch DEFAULT to a temp path so we don't touch ~/.kohakuterrarium.
        engine = _FakeEngine()
        att = WorkerSessionAttacher(
            engine, _FakeNotifier(), session_dir=tmp_path / "sess"
        )
        assert (tmp_path / "sess").is_dir()
        # No mutations expected on construction.
        assert att._graph_tees == {}
        assert att._graph_refs == {}

    async def test_default_dir_constant_is_path(self):
        assert isinstance(DEFAULT_WORKER_SESSION_DIR, Path)


class TestAttach:
    async def test_unknown_creature_silent(self, _attacher):
        # No creatures registered → attach is a no-op.
        await _attacher.attach("ghost")
        assert _attacher._graph_tees == {}

    async def test_attaches_new_store(self, _attacher, tmp_path):
        c = _FakeCreature(cid="c1", gid="g1")
        _attacher._engine._creatures["c1"] = c
        await _attacher.attach("c1")
        # Agent got a store attached.
        assert c.agent.attached
        # Tee was created.
        assert "g1" in _attacher._graph_tees
        assert "c1" in _attacher._graph_refs["g1"]
        # Store landed in the engine map.
        assert "g1" in _attacher._engine._session_stores
        # Cleanup
        _attacher.close_all()
        _attacher._engine._session_stores["g1"].close()

    async def test_reuses_engine_store(self, _attacher, tmp_path):
        from kohakuterrarium.session.store import SessionStore

        existing = SessionStore(str(tmp_path / "exist.kohakutr"))
        try:
            c = _FakeCreature(cid="c1", gid="g1")
            _attacher._engine._creatures["c1"] = c
            _attacher._engine._session_stores["g1"] = existing
            await _attacher.attach("c1")
            # Reused — no new store, same instance attached to agent.
            assert c.agent.attached[0] is existing
        finally:
            _attacher.close_all()
            existing.close()

    async def test_multiple_creatures_share_one_tee(self, _attacher):
        c1 = _FakeCreature(cid="c1", gid="g1")
        c2 = _FakeCreature(cid="c2", gid="g1")
        _attacher._engine._creatures["c1"] = c1
        _attacher._engine._creatures["c2"] = c2
        await _attacher.attach("c1")
        await _attacher.attach("c2")
        # Same Tee shared.
        assert len(_attacher._graph_tees) == 1
        assert _attacher._graph_refs["g1"] == {"c1", "c2"}
        _attacher.close_all()
        _attacher._engine._session_stores["g1"].close()


class _SlowOpen:
    """Hold the worker's store opening until released."""

    def __init__(self, monkeypatch):
        self.reached, self.release = threading.Event(), threading.Event()
        monkeypatch.setattr(_worker_session, "SessionStore", self._open)

    def _open(self, *args, **kwargs):
        self.reached.set()
        assert self.release.wait(20)
        return SessionStore(*args, **kwargs)

    async def during(self, attach, change):
        """Run ``attach`` and make ``change`` while the file opens."""
        task = asyncio.create_task(attach)
        assert await asyncio.to_thread(self.reached.wait, 20)
        change()
        self.release.set()
        return await task


class TestOpeningOffTheLoop:
    async def test_the_loop_runs_while_a_store_opens(self, _attacher, monkeypatch):
        witness = LoopWitness(asyncio.get_running_loop())

        def observed(*args, **kwargs):
            witness.observe()
            return SessionStore(*args, **kwargs)

        monkeypatch.setattr(_worker_session, "SessionStore", observed)
        creature = _attacher._engine._creatures["c1"] = _FakeCreature()
        await _attacher.attach("c1")
        assert witness.never_blocked
        [store] = creature.agent.attached
        assert store.load_meta()["agents"] == ["c1"]
        _attacher.close_all()
        store.close()

    async def test_a_store_that_arrives_meanwhile_is_joined(
        self, _attacher, monkeypatch, tmp_path
    ):
        creature = _attacher._engine._creatures["c1"] = _FakeCreature()
        other = SessionStore(tmp_path / "other.kohakutr")
        other.init_meta("other", "agent", "", "", ["c0"])

        def merged():
            creature.graph_id = "g2"
            _attacher._engine._session_stores["g2"] = other

        await _SlowOpen(monkeypatch).during(_attacher.attach("c1"), merged)
        try:
            assert creature.agent.attached == [other]
            assert other.load_meta()["agents"] == ["c0", "c1"]
            assert set(_attacher._graph_tees) == {"g2"}
            assert [p.name for p in tmp_path.glob("*.kohakutr")] == ["other.kohakutr"]
        finally:
            _attacher.close_all()
            other.close()

    async def test_a_graph_id_that_changes_names_the_file(
        self, _attacher, monkeypatch, tmp_path
    ):
        creature = _attacher._engine._creatures["c1"] = _FakeCreature()
        await _SlowOpen(monkeypatch).during(
            _attacher.attach("c1"), lambda: setattr(creature, "graph_id", "g2")
        )
        [store] = creature.agent.attached
        assert _attacher._engine._session_stores == {"g2": store}
        assert store.load_meta()["session_id"] == "g2"
        assert [p.name for p in tmp_path.glob("*.kohakutr")] == ["g2.kohakutr"]
        _attacher.close_all()
        store.close()

    async def test_a_creature_removed_meanwhile_leaves_nothing(
        self, _attacher, monkeypatch, tmp_path
    ):
        creature = _attacher._engine._creatures["c1"] = _FakeCreature()
        with pytest.raises(KeyError, match="was removed"):
            await _SlowOpen(monkeypatch).during(
                _attacher.attach("c1"), _attacher._engine._creatures.clear
            )
        assert creature.agent.attached == []
        assert not _attacher._engine._session_stores and not _attacher._graph_tees
        assert not list(tmp_path.glob("*.kohakutr*"))


def _left_in(directory):
    """Session files in ``directory``; Drive keeps its migration locks for good."""
    found = {p.name for p in directory.glob("*.kohakutr*")}
    return {name for name in found if not name.endswith(".migrate-lock")}


class TestStartAfterAttach:
    """``add_creature`` over the wire records a creature from its first turn."""

    @pytest.mark.parametrize("autosession", [True, False])
    @pytest.mark.parametrize("fails", [True, False])
    async def test_the_store_is_attached_before_the_start(
        self, tmp_path, monkeypatch, autosession, fails
    ):
        options = {"session_dir": str(tmp_path)} if autosession else {}
        async with Terrarium(**options) as engine:
            attacher = WorkerSessionAttacher(
                engine, _FakeNotifier(), session_dir=tmp_path
            )
            start, stores = Creature.start, []

            async def observed(creature):
                stores.append(creature.agent.session_store)
                if fails:
                    raise RuntimeError("no start")
                await start(creature)

            monkeypatch.setattr(Creature, "start", observed)
            adapter = TerrariumRuntimeAdapter(
                engine, _Registrar(), session_attacher=attacher
            )
            creature = await engine.add_creature(
                AgentConfig(name="scout"), start=False, session=False, io="none"
            )
            added = adapter._attach_then_start(creature, True)
            if fails:
                with pytest.raises(RuntimeError, match="no start"):
                    await added
                assert not engine.list_creatures() and not engine._session_stores
                assert not attacher._graph_tees
                assert _left_in(tmp_path) == set()
            else:
                await added
                assert creature.is_running
            assert len(stores) == 1 and isinstance(stores[0], SessionStore)
            attacher.close_all()

    @pytest.mark.parametrize("leaves", ["while attaching", "while starting"])
    async def test_a_failed_start_keeps_the_history_of_others(
        self, tmp_path, monkeypatch, leaves
    ):
        """The only other member of the graph leaves before the new one fails."""
        async with Terrarium() as engine:
            attacher = WorkerSessionAttacher(
                engine, _FakeNotifier(), session_dir=tmp_path
            )
            adapter = TerrariumRuntimeAdapter(
                engine, _Registrar(), session_attacher=attacher
            )
            build = {"start": False, "session": False, "io": "none"}
            old = await engine.add_creature(AgentConfig(name="old"), **build)
            await adapter._attach_then_start(old, True)
            old.agent.session_store.append_event("old", "note", {"content": "long ago"})
            path = old.agent.session_store.path
            new = await engine.add_creature(
                AgentConfig(name="new"), graph=old.graph_id, **build
            )

            async def leave_then_fail(*_args):
                await engine.remove_creature(old)
                raise RuntimeError("no start")

            if leaves == "while starting":
                monkeypatch.setattr(Creature, "start", leave_then_fail)
            else:
                monkeypatch.setattr(engine, "attach_session", leave_then_fail)
            with pytest.raises(RuntimeError, match="no start"):
                await adapter._attach_then_start(new, True)
            assert not engine.list_creatures() and not engine._session_stores
            with contextlib.closing(SessionStore(path, writer_lock=True)) as store:
                said = [e.get("content") for e in store.get_events("old")]
                assert "long ago" in said
            attacher.close_all()

    async def test_a_new_file_stays_once_another_creature_recorded_in_it(
        self, tmp_path, monkeypatch
    ):
        async with Terrarium() as engine:
            attacher = WorkerSessionAttacher(
                engine, _FakeNotifier(), session_dir=tmp_path
            )
            adapter = TerrariumRuntimeAdapter(
                engine, _Registrar(), session_attacher=attacher
            )
            build = {"start": False, "session": False, "io": "none"}
            new = await engine.add_creature(AgentConfig(name="new"), **build)
            paths = []

            async def visited_then_fail(_creature):
                guest = await engine.add_creature(
                    AgentConfig(name="guest"), graph=new.graph_id, **build
                )
                await attacher.attach(guest.creature_id)
                store = guest.agent.session_store
                store.append_event("guest", "note", {"content": "was here"})
                paths.append(store.path)
                await engine.remove_creature(guest)
                raise RuntimeError("no start")

            monkeypatch.setattr(Creature, "start", visited_then_fail)
            with pytest.raises(RuntimeError, match="no start"):
                await adapter._attach_then_start(new, True)
            assert not engine._session_stores
            with contextlib.closing(SessionStore(paths[0], writer_lock=True)) as store:
                said = [e.get("content") for e in store.get_events("guest")]
                assert "was here" in said
            attacher.close_all()


async def test_both_sides_of_a_split_keep_recording(tmp_path):
    """A worker engine has no session dir; the member that leaves gets a file."""
    left = partial_path(tmp_path / "graph_1.kohakutr")
    left.write_bytes(b"x")
    os.utime(left, (time.time() - 3600,) * 2)
    async with Terrarium() as engine:
        attacher = WorkerSessionAttacher(engine, _FakeNotifier(), session_dir=tmp_path)
        pair = []
        for name in ("one", "two"):
            pair.append(
                await engine.add_creature(
                    AgentConfig(name=name),
                    graph=pair[0].graph_id if pair else None,
                    llm=ScriptedLLM(["ok"] * 4),
                    session=False,
                    io="headless",
                )
            )
            await attacher.attach(pair[-1].creature_id)
        # What a crash left behind goes with the first session.
        assert not left.exists()
        shared = pair[0].agent.session_store
        await engine.connect(*pair, channel="team")
        for creature in pair:
            assert (await creature.run("together", timeout=5)).ok
        await engine.disconnect(*pair)
        for creature in pair:
            assert (await creature.run("apart", timeout=5)).ok
        stores = {c.name: c.agent.session_store for c in pair}
        assert shared in stores.values() and len(set(stores.values())) == 2
        for creature in pair:
            store = stores[creature.name]
            assert engine._session_stores[creature.graph_id] is store
            assert Path(store.path) == tmp_path / f"{creature.graph_id}.kohakutr"
            said = {
                name: [
                    e["content"]
                    for e in store.get_events(name)
                    if e["type"] == "user_message"
                ]
                for name in ("one", "two")
            }
            other = "two" if creature.name == "one" else "one"
            assert said == {creature.name: ["together", "apart"], other: ["together"]}
        attacher.close_all()


class _Registrar(_FakeNotifier):
    def register_app_extension(self, *_args):
        pass


class TestDetach:
    async def test_detach_unknown_silent(self, _attacher):
        _attacher.detach("ghost")  # no-op
        assert _attacher._graph_tees == {}

    async def test_detach_keeps_tee_when_other_creatures_present(self, _attacher):
        c1 = _FakeCreature(cid="c1", gid="g1")
        c2 = _FakeCreature(cid="c2", gid="g1")
        _attacher._engine._creatures["c1"] = c1
        _attacher._engine._creatures["c2"] = c2
        await _attacher.attach("c1")
        await _attacher.attach("c2")
        _attacher.detach("c1")
        # Tee still alive — c2 is still attached.
        assert "g1" in _attacher._graph_tees
        assert "c2" in _attacher._graph_refs["g1"]
        _attacher.close_all()
        _attacher._engine._session_stores["g1"].close()

    async def test_detach_last_creature_tears_down_tee(self, _attacher):
        c1 = _FakeCreature(cid="c1", gid="g1")
        _attacher._engine._creatures["c1"] = c1
        await _attacher.attach("c1")
        _attacher.detach("c1")
        assert "g1" not in _attacher._graph_tees
        assert "g1" not in _attacher._graph_refs
        _attacher._engine._session_stores["g1"].close()

    async def test_detach_skips_unrelated_graphs(self, _attacher):
        # Two creatures in two different graphs. Detaching the creature
        # in graph g2 must skip g1 entirely (the ``continue`` arm) and
        # only tear down g2 — g1's Tee and refs are untouched.
        c1 = _FakeCreature(cid="c1", gid="g1")
        c2 = _FakeCreature(cid="c2", gid="g2")
        _attacher._engine._creatures["c1"] = c1
        _attacher._engine._creatures["c2"] = c2
        await _attacher.attach("c1")
        await _attacher.attach("c2")
        _attacher.detach("c2")
        # g1 untouched; g2 torn down.
        assert "g1" in _attacher._graph_tees
        assert _attacher._graph_refs["g1"] == {"c1"}
        assert "g2" not in _attacher._graph_tees
        assert "g2" not in _attacher._graph_refs
        _attacher.close_all()
        _attacher._engine._session_stores["g1"].close()
        _attacher._engine._session_stores["g2"].close()


class TestCloseAll:
    async def test_close_all_idempotent(self, _attacher):
        c1 = _FakeCreature(cid="c1", gid="g1")
        _attacher._engine._creatures["c1"] = c1
        await _attacher.attach("c1")
        _attacher.close_all()
        _attacher.close_all()
        assert _attacher._graph_tees == {}
        _attacher._engine._session_stores["g1"].close()
