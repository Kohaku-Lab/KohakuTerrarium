"""Unit tests for :mod:`kohakuterrarium.terrarium.session.autosession` (E2).

Pins the engine-owned persistence contract that replaces the manual
``SessionStore`` + ``init_meta`` + ``attach_session`` ceremony — and
the failure modes that ceremony used to invite (free-string
``config_type`` corrupting resumability, files stuck ``running``).
"""

import asyncio
import errno

import pytest

from kohakuterrarium.core.config.load import AgentConfig
from kohakuterrarium.core.config.serde import pack_agent_config
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.terrarium.session import autosession
from kohakuterrarium.terrarium.graph import checkpoint as graph_checkpoint
from kohakuterrarium.terrarium.creature.host import Creature
from kohakuterrarium.terrarium.drive.config import (
    DriveRuntimeConfig,
    default_registrations,
)
from kohakuterrarium.terrarium.engine.engine import Terrarium
from kohakuterrarium.testing.llm import ScriptedLLM
from kohakuterrarium.testing.terrarium import _FakeAgent
from tests.helpers.loop_witness import LoopWitness


def _prebuilt(name="alice"):
    return Creature(
        creature_id=name,
        name=name,
        agent=_FakeAgent(name=name),
        config_snapshot=pack_agent_config(AgentConfig(name=name)),
        build_pwd=".",
    )


async def test_a_session_that_found_no_room_leaves_no_file(tmp_path, monkeypatch):
    def full(_store, path, **_kwargs):
        path.touch()
        raise OSError(errno.ENOSPC, "No space left on device")

    monkeypatch.setattr(SessionStore, "__init__", full)
    engine = Terrarium(session_dir=str(tmp_path / "runs"))
    with pytest.raises(OSError):
        await engine.add_creature(_prebuilt("alice"), start=False)
    assert list((tmp_path / "runs").glob("*.kohakutr*")) == []


class TestAutosessionViaSessionDir:

    async def test_shutdown_closes_owned_store_when_stop_cancelled(self, tmp_path):
        # The stop loop can be cancelled mid-await; store closure runs in
        # a ``finally`` so a leaked writer lock (which blocks any later
        # adopt of the same file) can't outlive shutdown.
        t = Terrarium(session_dir=str(tmp_path / "runs"))
        c = await t.add_creature(_prebuilt("alice"), start=False)
        store = t._session_stores[c.graph_id]
        assert c.graph_id in t._owned_sessions
        # Force the shutdown loop to enter the stop branch, then have the
        # stop itself get cancelled. is_running now derives from status, so
        # the creature must look started (idle) — set _ever_started too.
        c._running = True
        c.agent._running = True
        c._ever_started = True
        t._running = True

        async def _cancelled_stop(*_args, **_kwargs):
            raise asyncio.CancelledError()

        c.stop = _cancelled_stop
        with pytest.raises(asyncio.CancelledError):
            await t.shutdown()
        # Cancellation propagated, but the owned store was still closed
        # and the engine still marked itself stopped.
        assert getattr(store, "_closed", False) is True
        assert t._running is False


class TestSessionArg:
    async def test_explicit_path_mints_exactly_there(self, tmp_path):
        target = tmp_path / "sub" / "student-42.kohakutr"
        t = Terrarium()
        try:
            c = await t.add_creature(
                _prebuilt("grader"), start=False, session=str(target)
            )
            assert target.exists()
            meta = t._session_stores[c.graph_id].load_meta()
            assert meta["agents"] == ["grader"]
        finally:
            await t.shutdown()
        # Closed on shutdown.
        reopened = SessionStore(target)
        try:
            assert reopened.load_meta()["status"] == "paused"
        finally:
            reopened.close(update_status=False)

    async def test_joining_graph_with_closed_store_rebuilds(self, tmp_path):
        # Defensive: a closed store in engine._session_stores (e.g. after a
        # merge replaced it) must not be attached; a fresh store is minted.
        t = Terrarium(session_dir=str(tmp_path / "runs"))
        try:
            first = await t.add_creature(_prebuilt("alice"), start=False)
            stale = t._session_stores[first.graph_id]
            stale.close(update_status=False)
            # New creature on the same graph — previously would attach the
            # closed store and lose its session.
            await t.add_creature(_prebuilt("bob"), graph=first.graph_id, start=False)
            new_store = t._session_stores[first.graph_id]
            assert not getattr(new_store, "_closed", False)
            # The fresh store serves the joining creature; alice's history
            # lived in the closed store and is unrecoverable by design.
            meta = new_store.load_meta()
            assert "bob" in set(meta["agents"])
        finally:
            await t.shutdown()


class TestInitMetaValidation:
    def test_free_string_config_type_rejected(self, tmp_path):
        # The HW4 corruption: ``config_type="creature"`` silently made
        # 61 session files unresumable.  Now it fails AT WRITE TIME.
        store = SessionStore(tmp_path / "bad.kohakutr")
        try:
            with pytest.raises(ValueError, match="config_type must be"):
                store.init_meta(
                    session_id="x",
                    config_type="creature",
                    config_path="",
                    pwd=".",
                    agents=[],
                )
        finally:
            store.close(update_status=False)


class TestSessionReplacement:
    async def test_failed_replacement_keeps_old_writer_live(self, tmp_path):
        t = Terrarium(
            pwd=str(tmp_path),
            drive_config=DriveRuntimeConfig(enabled=True),
            drive_registrations=default_registrations(),
        )
        cfg = AgentConfig(name="alice", system_prompt="Reply briefly.")
        c = await t.add_creature(
            cfg,
            llm=ScriptedLLM(["still working"]),
            io="headless",
            session=tmp_path / "old.kohakutr",
            start=False,
        )
        old = t._session_stores[c.graph_id]
        blocker = tmp_path / "not-a-directory"
        blocker.write_text("block", encoding="utf-8")
        target = blocker / "new.kohakutr"
        try:
            with pytest.raises(OSError):
                await t.attach_session(c.graph_id, target)
            assert t._session_stores[c.graph_id] is old
            assert not old._closed
            assert c.agent.session_store is old
            assert c.graph_id in t._owned_sessions
            old.append_event("alice", "user_input", {"content": "after failure"})
            old.flush()
            typed = [e for e in old.get_events("alice") if e["type"] == "user_input"]
            assert [e["content"] for e in typed] == ["after failure"]
        finally:
            await t.shutdown()

    @pytest.mark.parametrize("reattach", [False, True])
    async def test_same_path_attach_and_join_reuse_writer(self, tmp_path, reattach):
        t = Terrarium(pwd=str(tmp_path))
        target = tmp_path / "shared.kohakutr"
        c = await t.add_creature(
            AgentConfig(name="alice"),
            llm=ScriptedLLM(["a"]),
            io="headless",
            session=target,
            start=False,
        )
        old = t._session_stores[c.graph_id]
        try:
            if reattach:
                await t.attach_session(c.graph_id, target.resolve().as_uri())
            assert t._session_stores[c.graph_id] is old
            sibling = await t.add_creature(
                AgentConfig(name="bob"),
                llm=ScriptedLLM(["b"]),
                io="headless",
                graph=c.graph_id,
                session=str(target),
                start=False,
            )
            assert sibling.agent.session_store is old
            assert c.agent.session_store is old
            assert set(old.load_meta()["agents"]) == {"alice", "bob"}
            assert c.graph_id in t._owned_sessions
        finally:
            await t.shutdown()

    async def test_replacement_by_new_creature_preserves_ownership(self, tmp_path):
        t = Terrarium(pwd=str(tmp_path))
        c = await t.add_creature(
            AgentConfig(name="alice"),
            llm=ScriptedLLM(["a"]),
            io="headless",
            session=tmp_path / "first.kohakutr",
            start=False,
        )
        old = t._session_stores[c.graph_id]
        try:
            sibling = await t.add_creature(
                AgentConfig(name="bob"),
                llm=ScriptedLLM(["b"]),
                io="headless",
                graph=c.graph_id,
                session=tmp_path / "second.kohakutr",
                start=False,
            )
            new = t._session_stores[c.graph_id]
            assert new is not old and old._closed
            assert c.agent.session_store is sibling.agent.session_store is new
            assert c.graph_id in t._owned_sessions
        finally:
            await t.shutdown()

    def test_mint_metadata_failure_releases_writer(self, tmp_path):
        t = Terrarium()
        target = tmp_path / "invalid.kohakutr"
        with pytest.raises(ValueError, match="config_type"):
            autosession.mint_store(t, "graph", path=target, config_type="invalid")
        reopened = SessionStore(target, writer_lock=True)
        reopened.close(update_status=False)

    @pytest.mark.parametrize("minted", [True, False])
    async def test_cancelled_checkpoint_restores_writer_and_bindings(
        self, tmp_path, minted
    ):
        t = Terrarium(
            pwd=str(tmp_path),
            drive_config=DriveRuntimeConfig(enabled=True),
            drive_registrations=default_registrations(),
        )
        c = await t.add_creature(
            AgentConfig(name="alice"),
            llm=ScriptedLLM(["a"]),
            io="headless",
            session=tmp_path / "old.kohakutr",
            start=True,
        )
        await c.wait_restoration_ready()
        for _ in range(1000):
            if c.graph_id in t._drive_runtime._registry._ready_graphs:
                break
            await asyncio.sleep(0.01)
        assert c.graph_id in t._drive_runtime._registry._ready_graphs
        old = t._session_stores[c.graph_id]
        target = tmp_path / "candidate.kohakutr"
        candidate = (
            target if minted else autosession.mint_store(t, c.graph_id, path=target)
        )
        lock = graph_checkpoint._engine_locks(t)[c.graph_id]
        await lock.acquire()
        task = asyncio.create_task(t.attach_session(c.graph_id, candidate))
        try:
            for _ in range(1000):
                if c.agent.session_store is not old:
                    break
                await asyncio.sleep(0.01)
            assert c.agent.session_store is not old
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task
            assert t._session_stores[c.graph_id] is old
            assert c.agent.session_store is old
            assert not old._closed
            assert c.graph_id in t._owned_sessions
            old.append_event("alice", "user_input", {"content": "after cancellation"})
            old.flush()
            assert t._drive_runtime._registry._bound_stores[c.graph_id] is old
            for _ in range(1000):
                if c.graph_id in t._drive_runtime._registry._ready_graphs:
                    break
                await asyncio.sleep(0.01)
            assert c.graph_id in t._drive_runtime._registry._ready_graphs
            if minted:
                reopened = SessionStore(target, writer_lock=True)
                reopened.close(update_status=False)
            else:
                assert (
                    not candidate._closed
                )  # Caller retains failed external candidates.
        finally:
            lock.release()
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
            await t.shutdown()
            if not minted:
                candidate.close(update_status=False)


class TestStoresOpenAndCloseOffTheLoop:
    async def test_add_attach_and_shutdown_keep_the_loop_running(
        self, tmp_path, monkeypatch
    ):
        opened = LoopWitness(asyncio.get_running_loop())
        closed = LoopWitness(asyncio.get_running_loop())
        mint, close = autosession.mint_store, SessionStore.close

        def observed_mint(*args, **kwargs):
            opened.observe()
            return mint(*args, **kwargs)

        def observed_close(store, *args, **kwargs):
            closed.observe()
            return close(store, *args, **kwargs)

        monkeypatch.setattr(autosession, "mint_store", observed_mint)
        monkeypatch.setattr(SessionStore, "close", observed_close)
        t = Terrarium(session_dir=tmp_path / "sessions")
        await t.add_creature(_prebuilt("alice"), start=False)
        bob = await t.add_creature(_prebuilt("bob"), start=False, session=False)
        await t.attach_session(bob.graph_id, tmp_path / "bob.kohakutr")
        await t.shutdown()
        assert len(opened.results) == 2 and opened.never_blocked
        assert len(closed.results) == 2 and closed.never_blocked

    async def test_a_creature_starts_only_once_its_store_is_open(
        self, tmp_path, monkeypatch
    ):
        order = []
        mint = autosession.mint_store

        def recorded(*args, **kwargs):
            store = mint(*args, **kwargs)
            order.append("opened")
            return store

        monkeypatch.setattr(autosession, "mint_store", recorded)
        creature = _prebuilt("alice")
        start = creature.agent.start

        async def started():
            order.append("started")
            await start()

        creature.agent.start = started
        async with Terrarium(session_dir=tmp_path) as t:
            await t.add_creature(creature)
            assert order == ["opened", "started"]

    @pytest.mark.parametrize("existing", [False, True])
    async def test_a_failed_start_removes_only_a_file_it_created(
        self, tmp_path, existing
    ):
        target = tmp_path / "run.kohakutr"
        if existing:
            SessionStore(target).close()
        creature = _prebuilt("alice")

        async def broken():
            raise RuntimeError("no start")

        creature.agent.start = broken
        async with Terrarium() as t:
            with pytest.raises(RuntimeError, match="no start"):
                await t.add_creature(creature, session=target)
            assert t.list_creatures() == []
        assert target.exists() is existing

    async def test_a_creature_merged_while_starting_joins_that_session(self, tmp_path):
        async with Terrarium(session_dir=tmp_path) as t:
            await t.add_creature(_prebuilt("alice"), start=False)
            bob = _prebuilt("bob")
            start = bob.agent.start

            async def merged_meanwhile():
                await t.connect("alice", "bob", channel="c")
                await start()

            bob.agent.start = merged_meanwhile
            await t.add_creature(bob)
            [store] = {id(s): s for s in t._session_stores.values()}.values()
            assert store.path == t.get_creature("alice").agent.session_store.path
            assert bob.agent.session_store is store
            assert sorted(store.meta["agents"]) == ["alice", "bob"]
            assert not (tmp_path / "bob.kohakutr").exists()


async def test_a_failed_start_keeps_a_file_it_cannot_read(tmp_path, monkeypatch):
    path = tmp_path / "new.kohakutr"
    engine = Terrarium()
    store = SessionStore(path, writer_lock=True)
    engine._session_stores["gone"] = store

    def unreadable(_store):
        raise OSError("disk error")

    monkeypatch.setattr(SessionStore, "discover_agents_from_events", unreadable)
    await autosession.end_failed_session(engine, "gone", [str(path)], ["new"])
    assert path.exists() and not engine._session_stores
    # The lock is free again.
    SessionStore(path, writer_lock=True).close()
