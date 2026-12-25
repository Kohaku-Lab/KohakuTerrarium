"""Unit tests for :mod:`kohakuterrarium.terrarium.resume.resume`.

The two real branches load actual Agents from a saved store, which we
short-circuit by patching :func:`resume_agent_async` and
:func:`detect_session_type`. Engine + Creature integration stays real.
"""

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

import kohakuterrarium.terrarium.graph.topology as _topo
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.terrarium.config import TerrariumConfig
from kohakuterrarium.terrarium.resume import resume as resume_mod
from kohakuterrarium.testing.terrarium import TestTerrariumBuilder, _FakeAgent
from kohakuterrarium.session.readonly.metadata import (
    read_session_meta as read_meta_strict,
)
from kohakuterrarium.session.readonly.target import resolve_resume_path
from kohakuterrarium.terrarium.creature.host import Creature
from kohakuterrarium.terrarium.engine.engine import Terrarium
from kohakuterrarium.terrarium.graph.manifest import (
    GraphManifest,
    ManifestCreature,
    save_manifest,
)

# ── resume_into_engine dispatch ───────────────────────────────


async def _async_noop(*_a, **_k):
    return None


class TestResumeIntoEngine:
    async def test_pwd_and_workspace_overrides_are_mutually_exclusive(self, tmp_path):
        t = await TestTerrariumBuilder().build()
        try:
            with pytest.raises(ValueError, match="mutually exclusive"):
                await resume_mod.resume_into_engine(
                    t,
                    tmp_path / "saved.kohakutr",
                    pwd=str(tmp_path),
                    workspace_overrides={"creature:a": str(tmp_path)},
                )
        finally:
            await t.shutdown()

    @pytest.fixture(autouse=True)
    def _stub_legacy_workspace_preflight(self, monkeypatch):
        monkeypatch.setattr(
            resume_mod,
            "preflight_legacy_workspace",
            lambda path, pwd=None: str(pwd or "."),
        )
        monkeypatch.setattr(resume_mod, "read_session_meta", lambda path: {})
        monkeypatch.setattr(
            resume_mod,
            "resolve_resume_path",
            lambda path: (
                resolve_resume_path(path) if Path(path).exists() else Path(path)
            ),
        )

    async def test_resume_selects_latest_readable_version_before_preflight(
        self, monkeypatch, tmp_path
    ):
        base = tmp_path / "saved.kohakutr"
        old = SessionStore(base)
        old.meta["format_version"] = 1
        old.meta["pwd"] = str(tmp_path)
        old.close(update_status=False)
        latest_path = tmp_path / "saved.kohakutr.v2"
        latest = SessionStore(latest_path)
        latest.meta["format_version"] = 2
        manifest = GraphManifest(
            graph_id="new-graph",
            creatures=(
                ManifestCreature(
                    creature_id="c1",
                    name="one",
                    config_snapshot={"name": "one"},
                    source_ref=None,
                    pwd=str(tmp_path),
                    is_privileged=False,
                    parent_creature_id=None,
                ),
            ),
            channels=(),
            listen=(),
            send=(),
            revision=1,
        )
        save_manifest(latest, manifest)
        latest.close(update_status=False)
        seen = []
        real_read = read_meta_strict

        def read_meta(path):
            seen.append(Path(path))
            return real_read(path)

        async def manifest_resume(*args, **kwargs):
            return "new-graph"

        monkeypatch.setattr(resume_mod, "read_session_meta", read_meta)
        monkeypatch.setattr(resume_mod, "_resume_manifest_into_engine", manifest_resume)
        monkeypatch.setattr(
            resume_mod,
            "detect_session_type",
            lambda store: pytest.fail("legacy branch must not run"),
        )
        t = await TestTerrariumBuilder().build()
        try:
            graph_id = await resume_mod.resume_into_engine(t, base)
        finally:
            await t.shutdown()

        assert graph_id == "new-graph"
        assert seen == [latest_path]

    async def test_unknown_session_type_raises(self, tmp_path):
        path = tmp_path / "x.kohakutr"
        store = SessionStore(path)
        store.init_meta("x", "agent", "x", str(tmp_path), ["alice"])
        store.meta["config_type"] = "bogus"
        store.close(update_status=False)
        t = await TestTerrariumBuilder().build()
        try:
            with pytest.raises(ValueError, match="Unknown saved-session"):
                await resume_mod.resume_into_engine(t, path)
        finally:
            await t.shutdown()

    async def test_terrarium_resume_no_autosession_ghost(self, monkeypatch, tmp_path):
        # REGRESSION PIN: resuming a terrarium into an engine that has
        # autosession configured (``Terrarium(session_dir=...)`` — every
        # API-server engine) must NOT let ``apply_recipe`` mint a fresh
        # ``<new_gid>.kohakutr``.  The saved store attaches right after,
        # so the minted file would be an instantly-orphaned ghost stuck
        # at ``status="running"`` in the saved-session list, plus a
        # leaked open SQLite handle.
        monkeypatch.setattr(resume_mod, "detect_session_type", lambda p: "terrarium")
        path = tmp_path / "saved.kohakutr"
        store = SessionStore(path)
        try:
            store.init_meta("saved", "terrarium", "/tmp/recipe.yaml", ".", [])
        finally:
            store.close(update_status=False)

        fake_config = TerrariumConfig(name="t", creatures=[], channels=[])
        monkeypatch.setattr(resume_mod, "load_terrarium_config", lambda p: fake_config)
        monkeypatch.setattr(
            resume_mod,
            "inject_saved_state_async",
            lambda *a, **kw: _async_noop(),
        )
        monkeypatch.setattr(
            resume_mod._checkpoint, "checkpoint", AsyncMock(return_value=True)
        )

        session_dir = tmp_path / "sessions"
        session_dir.mkdir()
        t = Terrarium(session_dir=str(session_dir))
        try:
            gid = await resume_mod.resume_into_engine(t, path)
            attached = t._session_stores.get(gid)
            assert attached is not None
            # No ghost store file was minted next to the saved session.
            assert list(session_dir.glob("*.kohakutr")) == []
            # The engine owns exactly the RESUMED store (it opened the
            # file, so shutdown must close it — a leaked writer lock
            # blocks any later adopt) and nothing else.
            assert len(t._owned_sessions) == 1
        finally:
            await t.shutdown()
        assert attached._closed is True
        reopened = SessionStore(path, writer_lock=True)
        reopened.close(update_status=False)

    def _write_terrarium_session(self, tmp_path) -> "Path":
        # A real terrarium-typed session file so the resume path opens it
        # under a writer lock (the leak surfaces as an un-reopenable file).
        path = tmp_path / "saved.kohakutr.v2"
        s = SessionStore(str(path))
        try:
            s.meta["format_version"] = 2
            s.init_meta(
                "sess", "terrarium", "/tmp/recipe.yaml", str(tmp_path), ["alice"]
            )
            s.flush()
        finally:
            s.close()
        return path

    async def test_terrarium_resume_config_load_failure_closes_store(
        self, monkeypatch, tmp_path
    ):
        # A failure AFTER the store opens (here: the recipe fails to load)
        # must release the writer lock the resume held, or the .kohakutr
        # can never be re-opened by a fresh writer.
        path = self._write_terrarium_session(tmp_path)

        # Hold a reference to the opened store so a leaked handle can't be
        # silently GC-collected before the assertion (that would release
        # the OS lock and mask the bug).
        opened = {}
        real_open = resume_mod._open_store_with_migration

        def _capture_open(p, **kw):
            store = real_open(p, **kw)
            opened["store"] = store
            return store

        monkeypatch.setattr(resume_mod, "_open_store_with_migration", _capture_open)

        def _boom(_cfg_path):
            raise RuntimeError("recipe load failed")

        monkeypatch.setattr(resume_mod, "load_terrarium_config", _boom)

        t = await TestTerrariumBuilder().build()
        try:
            with pytest.raises(RuntimeError, match="recipe load failed"):
                await resume_mod.resume_into_engine(t, path)
            # The store the resume opened was closed (writer lock released).
            assert getattr(opened["store"], "_closed", False) is True
            # A fresh writer can reopen the file.
            reopened = SessionStore(str(path), writer_lock=True)
            reopened.close()
        finally:
            await t.shutdown()

    async def test_terrarium_resume_inject_failure_rolls_back(
        self, monkeypatch, tmp_path
    ):
        # A failure DURING per-creature injection must both release the
        # store's writer lock AND remove the creatures this adoption
        # already added — a half-resumed graph must not survive.
        path = self._write_terrarium_session(tmp_path)

        fake_config = TerrariumConfig(name="t", creatures=[], channels=[])
        monkeypatch.setattr(resume_mod, "load_terrarium_config", lambda p: fake_config)

        opened = {}
        real_open = resume_mod._open_store_with_migration

        def _capture_open(p, **kw):
            store = real_open(p, **kw)
            opened["store"] = store
            return store

        monkeypatch.setattr(resume_mod, "_open_store_with_migration", _capture_open)

        engine_holder = {}

        async def _fake_apply_recipe(config, pwd=None, created_ids=None, **_):
            t = engine_holder["t"]
            agent = _FakeAgent(name="alice")
            agent.attach_session_store = lambda s: None
            c = Creature(
                creature_id="alice",
                name="alice",
                agent=agent,
                config=agent.config,
            )
            added = await t.add_creature(c, start=False)
            if created_ids is not None:
                created_ids.append(added.creature_id)
            return t._topology.graphs[c.graph_id]

        async def _boom(agent, store, name, saved=None, **_):
            raise RuntimeError("inject failed")

        monkeypatch.setattr(resume_mod, "inject_saved_state_async", _boom)

        t = await TestTerrariumBuilder().build()
        engine_holder["t"] = t
        t.apply_recipe = _fake_apply_recipe
        try:
            with pytest.raises(RuntimeError, match="inject failed"):
                await resume_mod.resume_into_engine(t, path)
            # The creature the failed adoption added was rolled back.
            assert "alice" not in t._creatures
            # The store the resume opened was closed (writer lock released).
            assert getattr(opened["store"], "_closed", False) is True
            reopened = SessionStore(str(path), writer_lock=True)
            reopened.close()
        finally:
            await t.shutdown()

    async def test_terrarium_resume_rollback_spares_concurrent_creature(
        self, monkeypatch, tmp_path
    ):
        # Reviewer repro: a creature a CONCURRENT task adds mid-adoption
        # must NOT be swept by the failed adoption's rollback. Only the
        # exact ids this adoption created are removed — never a global
        # before/after diff of the engine's creatures.

        path = self._write_terrarium_session(tmp_path)

        fake_config = TerrariumConfig(name="t", creatures=[], channels=[])
        monkeypatch.setattr(resume_mod, "load_terrarium_config", lambda p: fake_config)

        opened = {}
        real_open = resume_mod._open_store_with_migration

        def _capture_open(p, **kw):
            store = real_open(p, **kw)
            opened["store"] = store
            return store

        monkeypatch.setattr(resume_mod, "_open_store_with_migration", _capture_open)

        engine_holder = {}

        async def _fake_apply_recipe(config, pwd=None, created_ids=None, **_):
            t = engine_holder["t"]
            agent = _FakeAgent(name="alice")
            agent.attach_session_store = lambda s: None
            c = Creature(
                creature_id="alice",
                name="alice",
                agent=agent,
                config=agent.config,
            )
            added = await t.add_creature(c, start=False)
            if created_ids is not None:
                created_ids.append(added.creature_id)
            return t._topology.graphs[c.graph_id]

        async def _boom_inject(agent, store, name, saved=None, **_):
            # Stand in for a concurrent task landing an unrelated creature
            # after this adoption's own creature was added.
            t = engine_holder["t"]
            cc_agent = _FakeAgent(name="concurrent")
            cc = Creature(
                creature_id="concurrent",
                name="concurrent",
                agent=cc_agent,
                config=cc_agent.config,
            )
            cc.graph_id = _topo.add_creature(t._topology, "concurrent")
            t._creatures["concurrent"] = cc
            raise RuntimeError("inject failed")

        monkeypatch.setattr(resume_mod, "inject_saved_state_async", _boom_inject)

        t = await TestTerrariumBuilder().with_creature("preexisting").build()
        engine_holder["t"] = t
        t.apply_recipe = _fake_apply_recipe
        try:
            with pytest.raises(RuntimeError, match="inject failed"):
                await resume_mod.resume_into_engine(t, path)
            # (a) the adoption's own creature is rolled back;
            assert "alice" not in t._creatures
            # (b) the concurrent creature SURVIVES;
            assert "concurrent" in t._creatures
            # (c) the pre-existing creature survives;
            assert "preexisting" in t._creatures
            # (d) the store's writer lock was released.
            assert getattr(opened["store"], "_closed", False) is True
        finally:
            await t.shutdown()

    # ── Drive reconcile wiring (Phase F, design §6.5) ─────────────

    async def test_agent_resume_rollback_when_start_fails(self, monkeypatch, tmp_path):
        # Standalone-agent resume: ``add_creature`` inserts the creature
        # into the topology + ``_creatures`` BEFORE awaiting startup. If
        # ``start()`` fails, the creature must still be rolled back — the
        # id is recorded at insertion, not after ``add_creature`` returns.
        monkeypatch.setattr(resume_mod, "detect_session_type", lambda p: "agent")
        # Deterministic id so the leak is observable — the default mints a
        # random suffix, which would make an ``"alice" in`` check vacuous.
        monkeypatch.setattr(resume_mod, "_safe_creature_id", lambda name: name)

        path = tmp_path / "agent.kohakutr.v2"
        store = SessionStore(str(path), writer_lock=True)
        store.init_meta("agent", "agent", "/cfg", str(tmp_path), ["alice"])
        store.set_conversation_open(False)
        store.update_status("completed")

        fake_agent = _FakeAgent(name="alice")
        fake_agent.config = SimpleNamespace(name="alice")

        async def _boom_start():
            raise RuntimeError("start failed")

        fake_agent.start = _boom_start

        async def _resume_agent(
            path,
            pwd_override=None,
            io_mode=None,
            llm=None,
            *,
            input_module=None,
            output_module=None,
            mark_conversation_open=True,
            missing_images="warn",
            image_repair_confirmation=None,
        ):
            captured["mark_conversation_open"] = mark_conversation_open
            captured["missing_images"] = missing_images
            captured["image_repair_confirmation"] = image_repair_confirmation
            if mark_conversation_open:
                store.set_conversation_open(True)
                store.update_status("running")
            return fake_agent, store

        monkeypatch.setattr(resume_mod, "resume_agent_async", _resume_agent)
        captured = {}

        t = await TestTerrariumBuilder().with_creature("preexisting").build()
        try:
            with pytest.raises(RuntimeError, match="start failed"):
                await resume_mod.resume_into_engine(t, tmp_path / "agent.kohakutr.v2")
            # The half-adopted creature was rolled back; only the
            # pre-existing creature remains.
            assert "alice" not in t._creatures
            assert set(t._creatures) == {"preexisting"}
            # The store's writer lock was released.
            assert getattr(store, "_closed", False) is True
            assert captured["mark_conversation_open"] is False
            assert captured["missing_images"] == "warn"
            assert captured["image_repair_confirmation"] is None
            reopened = SessionStore.open_readonly(path)
            try:
                meta = reopened.load_meta()
                assert bool(meta["conversation_open"]) is False
                assert meta["status"] == "completed"
            finally:
                reopened.close()
        finally:
            await t.shutdown()

    async def test_terrarium_resume_failure_preserves_closed_lifecycle(
        self, monkeypatch, tmp_path
    ):
        path = tmp_path / "team.kohakutr"
        store = SessionStore(path)
        store.init_meta("team", "terrarium", "/cfg/team.yaml", str(tmp_path), ["root"])
        store.set_conversation_open(False)
        store.update_status("completed")
        store.close(update_status=False)

        monkeypatch.setattr(
            resume_mod,
            "load_terrarium_config",
            lambda _path: TerrariumConfig(name="team", creatures=[], channels=[]),
        )

        async def _fail_replay(engine, graph_id):  # noqa: ARG001
            raise RuntimeError("topology replay failed")

        monkeypatch.setattr(resume_mod._topo_snap, "replay", _fail_replay)

        engine = await TestTerrariumBuilder().build()
        try:
            with pytest.raises(RuntimeError, match="topology replay failed"):
                await resume_mod.resume_into_engine(engine, path)
            reopened = SessionStore.open_readonly(path)
            try:
                meta = reopened.load_meta()
                assert bool(meta["conversation_open"]) is False
                assert meta["status"] == "completed"
            finally:
                reopened.close()
        finally:
            await engine.shutdown()
