"""The session a creature is recorded in, from before its first turn."""

import asyncio
import contextlib
import threading

import pytest

from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.studio.node.sessions import start as node_start
from kohakuterrarium.studio.sessions import lifecycle, store_attach
from kohakuterrarium.terrarium import EventKind, Terrarium
from kohakuterrarium.terrarium.config import CreatureConfig, TerrariumConfig
from kohakuterrarium.terrarium.creature.host import Creature
from kohakuterrarium.terrarium.drive.runtime import DriveRuntime
from kohakuterrarium.terrarium.service.service import LocalTerrariumService
from kohakuterrarium.terrarium.session import autosession
from kohakuterrarium.testing.terrarium import TestTerrariumBuilder
from tests.helpers.loop_witness import LoopWitness


@pytest.mark.parametrize("engine_has_one", [True, False])
async def test_a_creature_is_not_recorded_in_a_store_that_a_merge_closed(
    tmp_path, monkeypatch, engine_has_one
):
    monkeypatch.setenv("KT_SESSION_DIR", str(tmp_path / "sessions"))
    async with await TestTerrariumBuilder().with_creature("alice").build() as engine:
        service = LocalTerrariumService(engine)
        alice = engine.get_creature("alice")
        closed, live = [SessionStore(tmp_path / f"{n}.kohakutr") for n in "ab"]
        for store in (closed, live):
            store.init_meta(alice.graph_id, "agent", "", "", ["bob"])
        closed.close()
        lifecycle.stores_for(service)[alice.graph_id] = closed
        engine._session_stores[alice.graph_id] = live if engine_has_one else closed

        await store_attach.attach_session_store_for_creature(service, alice)
        store = alice.agent.session_store
        assert (store is live) is engine_has_one
        assert lifecycle.get_session_store(service, alice.graph_id) is store
        store.append_event("alice", "note", {"content": "kept"})
        assert store.get_events("alice")[-1]["content"] == "kept"
        live.close()


def _start(service, kind, base_dir):
    if kind == "creature":
        return lifecycle.start_creature(service, config=AgentConfig(name="scout"))
    member = CreatureConfig(
        name="scout", config_data={"name": "scout"}, base_dir=base_dir
    )
    recipe = TerrariumConfig(name="team", creatures=[member], channels=[])
    return lifecycle.start_terrarium(service, config=recipe)


@pytest.mark.parametrize("kind", ["creature", "recipe"])
@pytest.mark.parametrize("autosession_on", [True, False])
class TestNewSessionBeforeTheStart:
    """A new session opens on a thread, and its creatures start afterwards."""

    async def test_the_loop_runs_and_the_start_is_recorded(
        self, tmp_path, monkeypatch, kind, autosession_on
    ):
        sessions = tmp_path / "sessions"
        monkeypatch.setenv("KT_SESSION_DIR", str(sessions))
        witness = LoopWitness(asyncio.get_running_loop())

        class Observed(SessionStore):
            def __init__(self, *args, **kwargs):
                witness.observe()
                super().__init__(*args, **kwargs)

        monkeypatch.setattr(autosession, "SessionStore", Observed)
        monkeypatch.setattr(node_start, "SessionStore", Observed)
        start, stores, events = Creature.start, [], []

        async def recording(creature):
            stores.append(creature.agent.session_store)
            await start(creature)

        monkeypatch.setattr(Creature, "start", recording)
        options = {"session_dir": str(sessions)} if autosession_on else {}
        async with Terrarium(**options) as engine:
            emit = engine._emit
            monkeypatch.setattr(
                engine, "_emit", lambda ev: (events.append(ev.kind), emit(ev))
            )
            session = await _start(LocalTerrariumService(engine), kind, tmp_path)
            assert witness.never_blocked
            assert stores == [engine._session_stores[session.session_id]]
            assert events.count(EventKind.CREATURE_STARTED) == 1
            [creature] = engine.list_creatures()
            await engine.start(creature)
            # Starting what already runs announces nothing.
            assert events.count(EventKind.CREATURE_STARTED) == 1

    async def test_a_failed_start_leaves_no_session(
        self, tmp_path, monkeypatch, kind, autosession_on
    ):
        sessions = tmp_path / "sessions"
        monkeypatch.setenv("KT_SESSION_DIR", str(sessions))

        async def refuse(_creature):
            raise RuntimeError("no start")

        monkeypatch.setattr(Creature, "start", refuse)
        options = {"session_dir": str(sessions)} if autosession_on else {}
        async with Terrarium(**options) as engine:
            service = LocalTerrariumService(engine)
            with pytest.raises(RuntimeError, match="no start"):
                await _start(service, kind, tmp_path)
            assert not engine.list_creatures() and not engine.list_graphs()
            assert not engine._session_stores and not lifecycle.stores_for(service)
            assert not list(sessions.glob("*.kohakutr*"))

    async def test_a_start_that_is_cancelled_while_the_file_opens_leaves_none(
        self, tmp_path, monkeypatch, kind, autosession_on
    ):
        sessions = tmp_path / "sessions"
        monkeypatch.setenv("KT_SESSION_DIR", str(sessions))
        reached, release = threading.Event(), threading.Event()
        real = SessionStore.init_meta

        def held(store, *args, **kwargs):
            reached.set()
            assert release.wait(30)
            return real(store, *args, **kwargs)

        monkeypatch.setattr(SessionStore, "init_meta", held)
        options = {"session_dir": str(sessions)} if autosession_on else {}
        async with Terrarium(**options) as engine:
            starting = asyncio.create_task(
                _start(LocalTerrariumService(engine), kind, tmp_path)
            )
            assert await asyncio.to_thread(reached.wait, 20)
            starting.cancel()
            release.set()
            with pytest.raises(asyncio.CancelledError):
                await starting
            assert not engine.list_creatures() and not engine._session_stores
            assert not list(sessions.glob("*.kohakutr*"))

    async def test_a_session_that_cannot_be_attached_leaves_no_file(
        self, tmp_path, monkeypatch, kind, autosession_on
    ):
        sessions = tmp_path / "sessions"
        monkeypatch.setenv("KT_SESSION_DIR", str(sessions))

        async def refuse(*_args):
            raise asyncio.CancelledError

        monkeypatch.setattr(DriveRuntime, "bind_graph_store", refuse)
        options = {"session_dir": str(sessions)} if autosession_on else {}
        async with Terrarium(**options) as engine:
            with pytest.raises(asyncio.CancelledError):
                await _start(LocalTerrariumService(engine), kind, tmp_path)
            assert not engine.list_creatures() and not engine._session_stores
            assert not list(sessions.glob("*.kohakutr*"))


@pytest.mark.parametrize("kind", ["creature", "recipe"])
@pytest.mark.parametrize("autosession_on", [True, False])
@pytest.mark.parametrize("newcomer_first", [True, False])
async def test_a_failed_start_keeps_the_history_of_others(
    tmp_path, monkeypatch, kind, autosession_on, newcomer_first
):
    """The new creature joins another graph, whose member leaves, then fails."""
    sessions = tmp_path / "sessions"
    monkeypatch.setenv("KT_SESSION_DIR", str(sessions))
    options = {"session_dir": str(sessions)} if autosession_on else {}
    async with Terrarium(**options) as engine:
        service = LocalTerrariumService(engine)
        old = await lifecycle.start_creature(service, config=AgentConfig(name="old"))
        [veteran] = engine.list_creatures()
        veteran.agent.session_store.append_event("old", "note", {"content": "long ago"})
        assert old.session_id == veteran.graph_id
        paths = []

        async def join_then_fail(creature):
            pair = [creature.creature_id, veteran.creature_id]
            await engine.connect(*(pair if newcomer_first else reversed(pair)))
            await engine.remove_creature(veteran)
            paths.append(creature.agent.session_store.path)
            raise RuntimeError("no start")

        monkeypatch.setattr(Creature, "start", join_then_fail)
        with pytest.raises(RuntimeError, match="no start"):
            await _start(service, kind, tmp_path)
        assert not engine.list_creatures() and not engine._session_stores
        # The file is whole and free for the next resume.
        [path] = paths
        with contextlib.closing(SessionStore(path, writer_lock=True)) as store:
            assert "long ago" in [e.get("content") for e in store.get_events("old")]


class TestChangesWhileTheStoreOpens:
    async def _attach_during(self, monkeypatch, engine, creature, change):
        reached, release = threading.Event(), threading.Event()

        def held(*args, **kwargs):
            reached.set()
            assert release.wait(30)
            return SessionStore(*args, **kwargs)

        monkeypatch.setattr(autosession, "SessionStore", held)
        task = asyncio.create_task(
            store_attach.attach_session_store_for_creature(
                LocalTerrariumService(engine), creature
            )
        )
        assert await asyncio.to_thread(reached.wait, 20)
        await change()
        release.set()
        await task

    async def test_a_store_that_arrives_meanwhile_is_joined(
        self, monkeypatch, tmp_path
    ):
        sessions = tmp_path / "sessions"
        monkeypatch.setenv("KT_SESSION_DIR", str(sessions))
        async with await TestTerrariumBuilder().with_creature("alice").build() as t:
            creature = t.get_creature("alice")
            other = SessionStore(tmp_path / "other.kohakutr")
            other.init_meta("other", "agent", "", "", ["bob"])

            async def arrive():
                t._session_stores[creature.graph_id] = other

            await self._attach_during(monkeypatch, t, creature, arrive)
            assert creature.agent.session_store is other
            assert other.load_meta()["agents"] == ["bob", "alice"]
            assert not list(sessions.glob("*.kohakutr*"))

    async def test_a_session_that_another_one_made_meanwhile_stays(
        self, monkeypatch, tmp_path
    ):
        monkeypatch.setenv("KT_SESSION_DIR", str(tmp_path))
        path = tmp_path / "alice.kohakutr"
        async with await TestTerrariumBuilder().with_creature("alice").build() as t:

            async def made_and_removed():
                with contextlib.closing(SessionStore(path, writer_lock=True)) as other:
                    other.append_event("alice", "user_input", {"content": "long ago"})
                await t.remove_creature("alice")

            with pytest.raises(KeyError, match="was removed"):
                await self._attach_during(
                    monkeypatch, t, t.get_creature("alice"), made_and_removed
                )
        with contextlib.closing(SessionStore.open_readonly(path)) as left:
            assert [e["content"] for e in left.get_events("alice")] == ["long ago"]

    async def test_a_creature_removed_meanwhile_leaves_nothing(
        self, monkeypatch, tmp_path
    ):
        sessions = tmp_path / "sessions"
        monkeypatch.setenv("KT_SESSION_DIR", str(sessions))
        async with await TestTerrariumBuilder().with_creature("alice").build() as t:
            creature = t.get_creature("alice")
            with pytest.raises(KeyError, match="was removed"):
                await self._attach_during(
                    monkeypatch, t, creature, lambda: t.remove_creature("alice")
                )
            assert not t._session_stores
            assert not list(sessions.glob("*.kohakutr*"))
