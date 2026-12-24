"""Unit tests for :mod:`kohakuterrarium.studio.sessions.store_attach`.

The attach body itself (mint / reuse / meta-append) is exercised end to
end through the ``lifecycle`` re-export in ``test_lifecycle_full.py``;
this file pins the pieces that live ONLY here: the session-dir resolver
and the retroactive channel-persistence walk.
"""

import asyncio
import contextlib
import threading
from types import SimpleNamespace

import pytest

from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.studio.node.sessions import start as node_start
from kohakuterrarium.studio.sessions import lifecycle, store_attach
from kohakuterrarium.terrarium import EventKind, Terrarium
from kohakuterrarium.terrarium.config import CreatureConfig, TerrariumConfig
from kohakuterrarium.terrarium.creature.host import Creature
from kohakuterrarium.terrarium.service.service import LocalTerrariumService
from kohakuterrarium.terrarium.session import autosession
from kohakuterrarium.testing.terrarium import TestTerrariumBuilder
from tests.helpers.loop_witness import LoopWitness


class TestSessionDir:
    def test_env_override_wins(self, monkeypatch, tmp_path):
        monkeypatch.setenv("KT_SESSION_DIR", str(tmp_path / "custom"))
        assert store_attach.session_dir() == str(tmp_path / "custom")

    def test_defaults_to_config_dir_sessions(self, monkeypatch, tmp_path):
        monkeypatch.delenv("KT_SESSION_DIR", raising=False)
        monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path / "cfg"))
        out = store_attach.session_dir()
        assert out.endswith("sessions")
        assert str(tmp_path / "cfg") in out


class TestRetroInstall:
    async def test_walks_registered_channels(self):
        t = await (
            TestTerrariumBuilder().with_creature("alice").with_channel("chat").build()
        )
        try:
            sid = t.get_creature("alice").graph_id
            # Should not raise — exercises the loop body.
            store_attach._retro_install_channel_persistence(t, sid)
        finally:
            await t.shutdown()

    def test_no_env_returns(self):
        engine = SimpleNamespace(_environments={})
        # No env for sid → early return.
        store_attach._retro_install_channel_persistence(engine, "ghost")


class TestReuseBranchIndexHook:
    """P0 regression pin — a store minted by the ENGINE (autosession)
    and merely REUSED by the studio attach must still be registered
    with the saved-sessions index sidecar, or the session never shows
    up in the saved list until a manual ``?refresh=true``."""

    async def test_reuse_attaches_index_hook(self, monkeypatch, tmp_path):
        calls = []
        monkeypatch.setattr(
            store_attach._index_hooks,
            "attach",
            lambda sid, store, sess_dir: calls.append((sid, store)),
        )
        monkeypatch.setenv("KT_SESSION_DIR", str(tmp_path))

        existing = SimpleNamespace()  # engine-minted store stand-in
        agent = SimpleNamespace(
            config=SimpleNamespace(name="alice"),
            attach_session_store=lambda store: None,
        )
        creature = SimpleNamespace(
            graph_id="graph_1", creature_id="alice_1", agent=agent
        )
        engine = SimpleNamespace(
            _session_stores={"graph_1": existing}, _environments={}
        )
        monkeypatch.setattr(store_attach, "as_engine", lambda svc: engine)
        monkeypatch.setattr(store_attach, "stores_for", lambda svc: {})
        monkeypatch.setattr(
            store_attach._autosession,
            "register_agents_in_meta",
            lambda store, names: None,
        )

        await store_attach.attach_session_store_for_creature(engine, creature)
        assert calls == [("graph_1", existing)]


class TestStaleClosedStoreSelfHeal:
    """A stale closed handle in the studio registry (left behind by a graph
    merge/split that replaced the store without refreshing stores_for) must
    be discarded in favor of the engine's live store — otherwise the newly
    added creature attaches a closed KVault and loses its whole session."""

    async def test_registry_closed_engine_open_prefers_engine(
        self, monkeypatch, tmp_path
    ):
        registry = {}
        closed = SimpleNamespace(_closed=True)
        live = SimpleNamespace(_closed=False)
        attached = []
        agent = SimpleNamespace(
            config=SimpleNamespace(name="alice"),
            attach_session_store=lambda store: attached.append(store),
        )
        creature = SimpleNamespace(
            graph_id="graph_1", creature_id="alice_1", agent=agent
        )
        engine = SimpleNamespace(
            _session_stores={"graph_1": live},
            _environments={},
            _topology=SimpleNamespace(graphs={"graph_1": object()}),
        )
        monkeypatch.setattr(store_attach, "as_engine", lambda svc: engine)
        monkeypatch.setattr(store_attach, "stores_for", lambda svc: registry)
        monkeypatch.setattr(
            store_attach._autosession,
            "register_agents_in_meta",
            lambda store, names: None,
        )
        monkeypatch.setattr(
            store_attach._index_hooks,
            "attach",
            lambda sid, store, sess_dir: None,
        )
        monkeypatch.setattr(
            store_attach._manifest,
            "checkpoint_graph",
            lambda engine, sid: None,
        )

        registry["graph_1"] = closed  # stale handle
        await store_attach.attach_session_store_for_creature(engine, creature)

        assert attached == [live], "must attach the engine's live store"
        assert registry["graph_1"] is live, "registry must be refreshed"

    async def test_registry_closed_engine_closed_mints_new(self, monkeypatch, tmp_path):
        registry = {}
        closed = SimpleNamespace(_closed=True)
        minted = SimpleNamespace(_closed=False, path=str(tmp_path / "new.kohakutr"))
        attached = []
        agent = SimpleNamespace(
            config=SimpleNamespace(name="alice"),
            attach_session_store=lambda store: attached.append(store),
        )
        creature = SimpleNamespace(
            graph_id="graph_1", creature_id="alice_1", agent=agent
        )
        engine = SimpleNamespace(
            _session_stores={"graph_1": closed},
            _owned_sessions=set(),
            _environments={},
            _creatures={"alice_1": creature},
            _topology=SimpleNamespace(graphs={"graph_1": object()}),
        )
        monkeypatch.setattr(store_attach, "as_engine", lambda svc: engine)
        monkeypatch.setattr(store_attach, "stores_for", lambda svc: registry)
        monkeypatch.setattr(
            store_attach._autosession,
            "mint_store",
            lambda engine, sid, **kwargs: minted,
        )
        monkeypatch.setattr(
            store_attach._index_hooks,
            "attach",
            lambda sid, store, sess_dir: None,
        )
        monkeypatch.setattr(
            store_attach._manifest,
            "checkpoint_graph",
            lambda engine, sid: None,
        )

        registry["graph_1"] = closed
        await store_attach.attach_session_store_for_creature(engine, creature)

        assert attached == [minted], "must mint a fresh store"
        assert registry["graph_1"] is minted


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
            # Drive keeps its migration locks for good.
            left = {p.name for p in sessions.glob("*.kohakutr*")}
            assert not {name for name in left if not name.endswith(".migrate-lock")}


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
            assert release.wait(20)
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
