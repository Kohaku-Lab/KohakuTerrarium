"""Additional coverage tests for :mod:`kohakuterrarium.studio.sessions.lifecycle`.

Targets the branches the existing tests miss — package-ref resolution,
agent-list meta updates, channel-persistence retro-install, remote
stop_session swallow paths, find_creature root disambiguation.
"""

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from kohakuterrarium.errors import InvalidRequestError
from kohakuterrarium.studio.sessions import lifecycle
from kohakuterrarium.terrarium.config import CreatureConfig
from kohakuterrarium.terrarium.creature.host import Creature
from kohakuterrarium.terrarium.engine.engine import Terrarium
from kohakuterrarium.terrarium.service.service import (
    CreatureInfo,
    LocalTerrariumService,
)
from kohakuterrarium.testing.terrarium import TestTerrariumBuilder, _FakeAgent

# Session bookkeeping is instance-scoped (studio.sessions.registry) —
# each test builds its own engine/service, so no module-state reset is
# needed between tests.


# ── start_creature: package_ref + name application (96-98, 114) ──


class TestStartCreaturePackageRef:
    async def test_local_package_ref_resolution(self, monkeypatch):
        engine = Terrarium()
        svc = LocalTerrariumService(engine)
        agent = _FakeAgent(name="alice")
        agent.config = SimpleNamespace(name="alice")
        agent.session_store = None
        agent.executor = None
        agent.attach_session_store = lambda s: None
        fake_creature = Creature(
            creature_id="cid-x",
            name="alice",
            agent=agent,
            graph_id="g1",
            config=agent.config,
            is_privileged=True,
        )
        captured = {}

        async def _fake_add(cfg, *args, **kw):
            captured["cfg"] = cfg
            captured["name"] = kw.get("name")
            # Mirror the real engine: ``name=`` is applied INSIDE
            # add_creature (before autosession attaches the event
            # recorder) -- the P0 fix moved the rename here from a
            # post-hoc studio call.
            if kw.get("name"):
                fake_creature.name = kw["name"]
                agent.config.name = kw["name"]
            return fake_creature

        engine.add_creature = _fake_add
        engine._session_stores = {}
        engine._environments = {}
        engine.list_graphs = lambda: [
            SimpleNamespace(graph_id="g1", creature_ids={"cid-x"})
        ]
        engine.get_creature = lambda cid: fake_creature
        engine._creatures = {"cid-x": fake_creature}

        monkeypatch.setattr(
            lifecycle,
            "SessionStore",
            lambda p: SimpleNamespace(
                meta={},
                init_meta=lambda **kw: None,
                close=lambda: None,
            ),
        )
        try:
            sess = await lifecycle.start_creature(
                svc, config_path="@pkg/x", name="renamed"
            )
            # ``@pkg`` refs pass through verbatim — resolution happens
            # at the config-loader chokepoint inside add_creature (E1).
            assert captured["cfg"] == "@pkg/x"
            # Name was applied.
            assert sess.name == "renamed"
        finally:
            await engine.shutdown()

    async def test_remote_package_ref_resolution(self, monkeypatch):
        engine = Terrarium()
        svc = LocalTerrariumService(engine)
        captured = {}

        async def _fake_add(cfg, **kw):
            captured["cfg"] = cfg
            captured["on_node"] = kw.get("on_node")
            return CreatureInfo(
                creature_id="cid-r",
                name="r",
                graph_id="g-r",
                is_running=True,
                is_privileged=False,
                parent_creature_id=None,
                listen_channels=(),
                send_channels=(),
            )

        svc.add_creature = _fake_add
        try:
            await lifecycle.start_creature(
                svc, config_path="@pkg/x", on_node="worker-1"
            )
            # Remote spawns ship the @ref verbatim — the WORKER node
            # resolves it against its own installed packages.
            assert captured["cfg"] == "@pkg/x"
            assert captured["on_node"] == "worker-1"
        finally:
            await engine.shutdown()

    async def test_remote_missing_config_raises(self):
        engine = Terrarium()
        svc = LocalTerrariumService(engine)
        try:
            with pytest.raises(ValueError):
                await lifecycle.start_creature(svc, on_node="worker-1")
        finally:
            await engine.shutdown()


# ── attach_session_store_for_creature meta updates (214-219) ──


class TestAttachMetaUpdates:
    async def test_appends_new_agent_to_meta(self, tmp_path):
        t = await TestTerrariumBuilder().with_creature("alice").build()
        svc = LocalTerrariumService(t)
        try:
            from kohakuterrarium.session.store import SessionStore

            creature = t.get_creature("alice")
            creature.agent.config = SimpleNamespace(name="alice")
            creature.agent.attach_session_store = lambda s: None
            sid = creature.graph_id
            store = SessionStore(str(tmp_path / "p.kohakutr"))
            store.init_meta(
                session_id=sid,
                config_type="agent",
                config_path="",
                pwd="",
                agents=["bob"],
            )
            t._session_stores[sid] = store
            try:
                await lifecycle.attach_session_store_for_creature(svc, creature)
                agents = store.meta["agents"]
                assert "alice" in agents
                assert "bob" in agents
                # Two agents → promote to terrarium.
                assert store.meta["config_type"] == "terrarium"
            finally:
                store.close()
        finally:
            await t.shutdown()

    async def test_skips_when_agent_already_listed(self, tmp_path):
        t = await TestTerrariumBuilder().with_creature("alice").build()
        svc = LocalTerrariumService(t)
        try:
            from kohakuterrarium.session.store import SessionStore

            creature = t.get_creature("alice")
            creature.agent.config = SimpleNamespace(name="alice")
            creature.agent.attach_session_store = lambda s: None
            sid = creature.graph_id
            store = SessionStore(str(tmp_path / "p.kohakutr"))
            store.init_meta(
                session_id=sid,
                config_type="agent",
                config_path="",
                pwd="",
                agents=["alice"],
            )
            t._session_stores[sid] = store
            try:
                await lifecycle.attach_session_store_for_creature(svc, creature)
                # Agent list unchanged.
                assert store.meta["agents"] == ["alice"]
            finally:
                store.close()
        finally:
            await t.shutdown()


# ── start_terrarium package ref + config (276-278) ───────────


class TestStartTerrariumPackageRef:
    async def test_package_ref_resolves(self, monkeypatch, tmp_path):
        engine = Terrarium()
        svc = LocalTerrariumService(engine)
        from kohakuterrarium.terrarium.config import TerrariumConfig

        cfg = TerrariumConfig(name="t", creatures=[], channels=[])
        captured = {}

        monkeypatch.setattr(
            lifecycle,
            "load_terrarium_config",
            lambda p: (captured.setdefault("path", p), cfg)[1],
        )
        monkeypatch.setattr(lifecycle, "_session_dir", lambda: str(tmp_path))

        async def _apply(c, pwd=None, llm=None, strict=True, session=None, start=True):
            return SimpleNamespace(graph_id="g-new", creature_ids=set())

        engine.apply_recipe = _apply
        engine.attach_session = AsyncMock()
        engine.list_graphs = lambda: [
            SimpleNamespace(graph_id="g-new", creature_ids=set())
        ]
        engine._environments = {}
        try:
            await lifecycle.start_terrarium(svc, config_path="@pkg/t")
            # The @ref reaches ``load_terrarium_config`` verbatim — that
            # loader is the resolution chokepoint (E1).
            assert captured["path"] == "@pkg/t"
        finally:
            await engine.shutdown()


# ── list_sessions filter: on_node None (368) ──────────────────


class TestListSessionsFilter:
    async def test_meta_without_on_node_is_skipped(self):
        t = await TestTerrariumBuilder().build()
        svc = LocalTerrariumService(t)
        try:
            # A meta entry with no on_node should NOT appear in list.
            lifecycle.meta_for(svc)["sid-x"] = {"name": "n"}
            out = lifecycle.list_sessions(svc)
            assert not any(s.session_id == "sid-x" for s in out)
        finally:
            await t.shutdown()


# ── rename_session creature lookup error (463-464) ────────────


class TestRenameSessionCreatureMissing:
    async def test_creature_key_error_skipped(self, monkeypatch):
        t = await TestTerrariumBuilder().with_creature("alice").build()
        svc = LocalTerrariumService(t)
        try:
            gid = t.get_creature("alice").graph_id

            def _boom(cid):
                raise KeyError(cid)

            t.get_creature = _boom
            # Should swallow KeyError and continue.
            sess = lifecycle.rename_session(svc, gid, "new-name")
            assert sess.name == "new-name"
        finally:
            await t.shutdown()


# ── stop_session swallow paths (514-515, 527-530) ─────────────


class TestStopSessionSwallow:
    async def test_local_remove_creature_key_error_swallowed(self):
        t = await TestTerrariumBuilder().with_creature("alice").build()
        svc = LocalTerrariumService(t)
        try:
            gid = t.get_creature("alice").graph_id

            async def _boom(cid):
                raise KeyError(cid)

            t.remove_creature = _boom
            # Should not raise — swallows internal KeyError.
            await lifecycle.stop_session(svc, gid)
            assert gid not in lifecycle.meta_for(svc)
        finally:
            await t.shutdown()

    async def test_remote_unload_failure_preserves_metadata(self):
        t = await TestTerrariumBuilder().build()
        svc = LocalTerrariumService(t)

        async def _boom(**kwargs):
            raise KeyError("worker unavailable")

        svc._host = SimpleNamespace(request=_boom)
        try:
            lifecycle.meta_for(svc)["sid-r"] = {
                "on_node": "worker-1",
                "creature_id": "cid-r",
            }
            with pytest.raises(KeyError, match="worker unavailable"):
                await lifecycle.stop_session(svc, "sid-r")
            assert "sid-r" in lifecycle.meta_for(svc)
        finally:
            await t.shutdown()


# ── add_creature returns id (549-550) ─────────────────────────


class TestAddCreatureSuccess:
    async def test_returns_creature_id(self):
        t = await TestTerrariumBuilder().with_creature("alice").build()
        svc = LocalTerrariumService(t)
        try:
            gid = t.get_creature("alice").graph_id
            calls = []

            async def _add(cfg, graph=None, **kw):
                calls.append(("add", kw["start"], kw["is_privileged"], kw["pwd"]))
                return Creature(
                    creature_id="cid-new",
                    name="new",
                    agent=_FakeAgent(name="new"),
                )

            async def _start(cid):
                calls.append(("start", cid))

            t.add_creature = _add
            t.start = _start
            lifecycle.meta_for(svc)[gid] = {"pwd": "/work/team"}
            cfg = CreatureConfig(
                name="new", config_data={"name": "new"}, base_dir=Path(".")
            )
            out = await lifecycle.add_creature(svc, gid, cfg, is_privileged=True)
            assert out == "cid-new"
            # Added stopped in the session folder, store attached, then started.
            assert calls == [("add", False, True, "/work/team"), ("start", "cid-new")]
        finally:
            await t.shutdown()

    async def test_failed_start_removes_the_creature(self):
        t = await TestTerrariumBuilder().with_creature("alice").build()
        svc = LocalTerrariumService(t)
        removed = []
        try:
            gid = t.get_creature("alice").graph_id

            async def _add(cfg, graph=None, **kw):
                return Creature(
                    creature_id="cid-new", name="new", agent=_FakeAgent(name="new")
                )

            async def _start(cid):
                raise RuntimeError("boom")

            async def _remove(cid, **kw):
                removed.append((cid, kw))

            t.add_creature, t.start, t.remove_creature = _add, _start, _remove
            cfg = CreatureConfig(
                name="new", config_data={"name": "new"}, base_dir=Path(".")
            )
            with pytest.raises(RuntimeError, match="boom"):
                await lifecycle.add_creature(svc, gid, cfg)
            # Undoing the add never splits the session's other members apart.
            assert removed == [("cid-new", {"split": False})]
        finally:
            await t.shutdown()

    async def test_failed_add_does_not_enroll(self, tmp_path):
        t = await TestTerrariumBuilder().with_creature("alice").build()
        svc = LocalTerrariumService(t)
        try:
            gid = t.get_creature("alice").graph_id
            cfg = _inline("bad", tmp_path)
            cfg.listen_channels = ["no-such"]
            with pytest.raises(KeyError, match="no-such"):
                await lifecycle.add_creature(svc, gid, cfg)
            graph = t.get_graph(gid)
            assert t.get_graph(gid).creature_ids == {
                t.get_creature("alice").creature_id
            }
            assert graph.member_groups == {}
        finally:
            await t.shutdown()

    async def test_wires_listen_and_send_channels_before_start(self):
        t = await TestTerrariumBuilder().with_creature("alice").build()
        svc = LocalTerrariumService(t)
        calls, removed = [], []
        try:
            gid = t.get_creature("alice").graph_id

            async def _add(cfg, graph=None, **kw):
                return Creature(
                    creature_id="cid-new", name="new", agent=_FakeAgent(name="new")
                )

            async def _start(cid):
                calls.append(("start", cid))

            async def _wire(graph_id, cid, channel, direction, *, enabled=True):
                if channel == "ghost":
                    raise KeyError(f"channel {channel!r} not in session")
                calls.append(("wire", graph_id, cid, channel, direction))

            async def _remove(cid, **kw):
                removed.append(cid)

            t.add_creature, t.start, t.remove_creature = _add, _start, _remove
            svc.wire_creature = _wire
            cfg = CreatureConfig(
                name="new",
                config_data={"name": "new"},
                base_dir=Path("."),
                listen_channels=["team"],
                send_channels=["out"],
            )
            assert await lifecycle.add_creature(svc, gid, cfg) == "cid-new"
            assert calls == [
                ("wire", gid, "cid-new", "team", "listen"),
                ("wire", gid, "cid-new", "out", "send"),
                ("start", "cid-new"),
            ]
            calls.clear()
            cfg.listen_channels = ["ghost"]
            with pytest.raises(KeyError, match="ghost"):
                await lifecycle.add_creature(svc, gid, cfg)
            assert calls == []
            assert removed == ["cid-new"]
        finally:
            await t.shutdown()

    async def test_worker_session_takes_path_form_only(self):
        svc = LocalTerrariumService(Terrarium())
        captured = {}

        async def _remote_add(cfg, **kw):
            captured["cfg"], captured["kw"] = cfg, kw
            return CreatureInfo(
                creature_id="cid-r",
                name="r",
                graph_id="remote-g",
                is_running=True,
                is_privileged=True,
                parent_creature_id=None,
                listen_channels=(),
                send_channels=(),
            )

        svc.add_creature = _remote_add
        lifecycle.meta_for(svc)["remote-g"] = {"on_node": "w1", "pwd": "/srv/team"}
        try:
            with pytest.MonkeyPatch.context() as mp:
                mp.setattr(lifecycle, "host_engine_or_none", lambda _s: None)
                path_cfg = CreatureConfig(
                    name="r",
                    config_data={"name": "r", "base_config": "@kt-biome/creatures/swe"},
                    base_dir=Path("."),
                )
                out = await lifecycle.add_creature(
                    svc, "remote-g", path_cfg, is_privileged=True
                )
                assert out == "cid-r"
                assert captured["cfg"] == "@kt-biome/creatures/swe"
                assert captured["kw"]["name"] == "r"
                assert captured["kw"]["on_node"] == "w1"
                assert captured["kw"]["pwd"] == "/srv/team"
                assert captured["kw"]["enroll"] is True
                inline = CreatureConfig(
                    name="x",
                    config_data={"name": "x", "system_prompt": "hi"},
                    base_dir=Path("."),
                )
                with pytest.raises(InvalidRequestError, match="config path only"):
                    await lifecycle.add_creature(svc, "remote-g", inline)
                wired = CreatureConfig(
                    name="y",
                    config_data={"name": "y", "base_config": "/abs/y"},
                    base_dir=Path("."),
                    listen_channels=["team"],
                )
                with pytest.raises(InvalidRequestError):
                    await lifecycle.add_creature(svc, "remote-g", wired)
        finally:
            await svc.engine.shutdown()


# ── list_creatures KeyError continue (583-584, 587) ───────────


class TestListCreaturesKeyError:
    async def test_skips_missing_creature(self):
        t = await TestTerrariumBuilder().with_creature("alice").build()
        svc = LocalTerrariumService(t)
        try:
            gid = t.get_creature("alice").graph_id
            # Make get_creature raise so the for-loop skips.
            original = t.get_creature

            def _missing(cid):
                raise KeyError(cid)

            t.get_creature = _missing
            out = lifecycle.list_creatures(svc, gid)
            # All entries skipped → empty.
            assert out == []
            t.get_creature = original
        finally:
            await t.shutdown()

    async def test_host_node_fallback_via_node_id(self):
        t = await TestTerrariumBuilder().with_creature("alice").build()
        svc = LocalTerrariumService(t)
        try:
            gid = t.get_creature("alice").graph_id
            out = lifecycle.list_creatures(svc, gid)
            # default_home falls back to node_id ("_host").
            assert out[0]["home_node"] == "_host"
        finally:
            await t.shutdown()


# ── _build_session_handle KeyError continue (647-648) ─────────


class TestBuildSessionHandleKeyError:
    async def test_skips_missing_creature(self):
        t = await TestTerrariumBuilder().with_creature("alice").build()
        try:
            gid = t.get_creature("alice").graph_id

            def _missing(cid):
                raise KeyError(cid)

            t.get_creature = _missing
            sess = lifecycle._build_session_handle(t, gid)
            assert sess.creatures == []
        finally:
            await t.shutdown()


# ── find_creature: list_all not callable (728-729) ────────────


class TestFindCreatureNoListAll:
    async def test_session_underscore_no_list_creatures(self):
        t = await TestTerrariumBuilder().with_creature("alice").build()
        svc = LocalTerrariumService(t)
        try:
            expected = t.get_creature("alice")
            # Replace list_creatures with a non-callable so the
            # ``callable(list_all)`` check flips to False.
            t.list_creatures = "not-callable"
            # Falls back to direct get_creature (id match).
            c = lifecycle.find_creature(svc, "_", "alice")
            assert c is expected
        finally:
            await t.shutdown()


# ── find_creature root disambiguation (758-773) ───────────────


class TestFindCreatureRoot:
    async def test_root_by_creature_id(self):
        # Build a terrarium where the privileged creature has the literal
        # creature_id "root".
        from kohakuterrarium.terrarium.creature.host import Creature

        t = await TestTerrariumBuilder().with_creature("alice").build()
        svc = LocalTerrariumService(t)
        try:
            gid = t.get_creature("alice").graph_id
            root_creature = Creature(
                creature_id="root",
                name="not-root-name",
                agent=_FakeAgent(name="not-root-name"),
                is_privileged=True,
            )
            await t.add_creature(root_creature, graph=gid)
            # Lookup "root" must return the one with id "root".
            c = lifecycle.find_creature(svc, gid, "root")
            assert c.creature_id == "root"
        finally:
            await t.shutdown()

    async def test_root_by_name(self):
        from kohakuterrarium.terrarium.creature.host import Creature

        t = await TestTerrariumBuilder().with_creature("alice").build()
        svc = LocalTerrariumService(t)
        try:
            gid = t.get_creature("alice").graph_id
            # Privilege bob and name him root.
            root_creature = Creature(
                creature_id="bob-cid",
                name="root",
                agent=_FakeAgent(name="root"),
                is_privileged=True,
            )
            await t.add_creature(root_creature, graph=gid)
            c = lifecycle.find_creature(svc, gid, "root")
            assert c.name == "root"
        finally:
            await t.shutdown()

    async def test_root_falls_back_to_first_privileged(self):
        t = await TestTerrariumBuilder().with_creature("alice").build()
        svc = LocalTerrariumService(t)
        try:
            gid = t.get_creature("alice").graph_id
            alice = t.get_creature("alice")
            alice.is_privileged = True
            # alice doesn't have creature_id="root" or name="root", so
            # the resolver should fall through to the sorted-first
            # privileged creature.
            c = lifecycle.find_creature(svc, gid, "root")
            assert c is alice
        finally:
            await t.shutdown()

    async def test_root_unknown_when_no_privileged(self):
        t = await TestTerrariumBuilder().with_creature("alice").build()
        svc = LocalTerrariumService(t)
        try:
            gid = t.get_creature("alice").graph_id
            with pytest.raises(KeyError):
                lifecycle.find_creature(svc, gid, "root")
        finally:
            await t.shutdown()


class TestHotPluggedMembersStayInSession:
    async def test_channel_less_members_survive_an_unrelated_change(self, tmp_path):
        t = await TestTerrariumBuilder().with_creature("alice").build()
        svc = LocalTerrariumService(t)
        try:
            gid = t.get_creature("alice").graph_id
            await t.add_channel(gid, "scratch")
            bob = await lifecycle.add_creature(svc, gid, _inline("bob", tmp_path))
            carol = await lifecycle.add_creature(svc, gid, _inline("carol", tmp_path))
            alice = t.get_creature("alice").creature_id
            assert t.get_graph(gid).creature_ids == {alice, bob, carol}

            await t.remove_channel(gid, "scratch")

            assert t.get_graph(gid).creature_ids == {alice, bob, carol}
            assert [g.graph_id for g in t.list_graphs()] == [gid]
        finally:
            await t.shutdown()


def _inline(name: str, base: Path) -> CreatureConfig:
    return CreatureConfig(
        name=name,
        config_data={
            "name": name,
            "system_prompt": f"You are {name}.",
            "tool_format": "bracket",
            "input": {"type": "none"},
            "output": {"type": "stdout"},
        },
        base_dir=base,
    )
