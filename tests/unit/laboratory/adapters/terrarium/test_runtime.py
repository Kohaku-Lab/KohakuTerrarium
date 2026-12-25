"""Unit tests for :mod:`kohakuterrarium.laboratory.adapters.terrarium.runtime`.

Tests dispatch the adapter against a real :class:`Terrarium` engine
populated via ``TestTerrariumBuilder``; the lab transport is replaced
by a fake ``LabRegistrar`` so the test never touches a real socket.
"""

from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.laboratory._internal.app.app import AppMessage
from kohakuterrarium.laboratory.adapters._worker_session import WorkerSessionAttacher
from kohakuterrarium.laboratory.adapters.terrarium.runtime import (
    TerrariumRuntimeAdapter,
    _NotHostedHere,
)
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.sync import SessionMirrorWriter
from kohakuterrarium.terrarium.creature.host import Creature
from kohakuterrarium.testing.terrarium import TestTerrariumBuilder, _FakeAgent
from tests.helpers.waiting import wait_until


class _FakeNode:
    def __init__(self, client_id=None):
        self.client_id = client_id
        self.registered = {}
        self.unregistered = []

    def register_app_extension(self, ns, handler):
        self.registered[ns] = handler

    def unregister_app_extension(self, ns):
        self.unregistered.append(ns)
        self.registered.pop(ns, None)


class _MirrorLink:
    """Hands what a worker sends straight to the controller's mirror."""

    def __init__(self, mirror):
        self.mirror = mirror

    async def notify(self, *, to_node, namespace, type, body):
        await self.mirror._dispatch(_msg(type, body, sender="w1"))


def _msg(type_, body=None, sender="ctrl") -> AppMessage:
    return AppMessage(
        namespace=TerrariumRuntimeAdapter.NAMESPACE,
        type=type_,
        body=body or {},
        sender_node=sender,
        request_id=None,
        in_reply_to=None,
    )


async def _make_adapter():
    engine = await (
        TestTerrariumBuilder()
        .with_creature("alice", responses=["hi"])
        .with_creature("bob")
        .with_channel("chat")
        .with_connection("alice", "bob", channel="chat")
        .build()
    )
    return TerrariumRuntimeAdapter(engine, _FakeNode())


# ── construction ────────────────────────────────────────────────


class TestConstruction:
    async def test_init_registers(self):
        adapter = await _make_adapter()
        try:
            assert TerrariumRuntimeAdapter.NAMESPACE in adapter._node.registered
        finally:
            await adapter._engine.shutdown()

    async def test_detach(self):
        adapter = await _make_adapter()
        try:
            adapter.detach()
            assert TerrariumRuntimeAdapter.NAMESPACE in adapter._node.unregistered
        finally:
            await adapter._engine.shutdown()

    async def test_node_id_default_host(self):
        adapter = await _make_adapter()
        try:
            assert adapter.node_id == "_host"
        finally:
            await adapter._engine.shutdown()

    async def test_node_id_from_client(self):
        engine = await TestTerrariumBuilder().build()
        adapter = TerrariumRuntimeAdapter(engine, _FakeNode(client_id="w1"))
        assert adapter.node_id == "w1"
        await engine.shutdown()

    async def test_node_id_explicit(self):
        engine = await TestTerrariumBuilder().build()
        adapter = TerrariumRuntimeAdapter(engine, _FakeNode(), node_id="explicit")
        assert adapter.node_id == "explicit"
        await engine.shutdown()


# ── error mapping ───────────────────────────────────────────────


class TestErrorMapping:
    async def test_missing_package_is_not_found_without_spawning(self):
        engine = await TestTerrariumBuilder().build()
        adapter = TerrariumRuntimeAdapter(engine, _FakeNode())
        try:
            out = await adapter._dispatch(
                _msg(
                    "add_creature",
                    {"config": {"kind": "path", "value": "@missing/creatures/general"}},
                )
            )
            assert out["error"]["kind"] == "not_found"
            assert "Package not installed: missing" in out["error"]["message"]
            assert engine.list_creatures() == []
        finally:
            await engine.shutdown()

    async def test_not_hosted_here(self):
        adapter = await _make_adapter()
        try:
            out = await adapter._dispatch(
                _msg("remove_creature", {"creature_id": "ghost"})
            )
            assert out["error"]["kind"] == "creature_not_hosted"
        finally:
            await adapter._engine.shutdown()

    async def test_unknown_type_silent(self):
        adapter = await _make_adapter()
        try:
            # Unknown types surface as a structured ``unknown_type`` error
            # rather than crashing or returning a bare success.
            out = await adapter._dispatch(_msg("not-a-real-type"))
            assert out["error"]["kind"] == "unknown_type"
            assert "not-a-real-type" in out["error"]["message"]
        finally:
            await adapter._engine.shutdown()

    async def test_key_error_to_not_found(self):
        # The engine's start() raises KeyError for unknown creatures.
        adapter = await _make_adapter()
        try:
            # Bypass _require_hosted by directly calling _engine.start
            # — what we really want is the dispatch translation, so
            # exercise it via a path that goes through Engine internally.
            out = await adapter._dispatch(
                _msg("creature_status", {"creature_id": "ghost"})
            )
            # creature_status returns status: None for missing.
            assert out == {"status": None}
        finally:
            await adapter._engine.shutdown()


# ── topology reads ──────────────────────────────────────────────


class TestTopologyReads:
    async def test_node_id(self):
        adapter = await _make_adapter()
        try:
            out = await adapter._dispatch(_msg("node_id"))
            assert out == {"node_id": "_host"}
        finally:
            await adapter._engine.shutdown()

    async def test_list_creatures(self):
        adapter = await _make_adapter()
        try:
            out = await adapter._dispatch(_msg("list_creatures"))
            names = {c["name"] for c in out["creatures"]}
            assert names == {"alice", "bob"}
        finally:
            await adapter._engine.shutdown()

    async def test_get_creature_info_known(self):
        adapter = await _make_adapter()
        try:
            out = await adapter._dispatch(
                _msg("get_creature_info", {"creature_id": "alice"})
            )
            assert out["creature_info"] is not None
            assert out["creature_info"]["name"] == "alice"
        finally:
            await adapter._engine.shutdown()

    async def test_get_creature_info_missing_returns_null(self):
        adapter = await _make_adapter()
        try:
            out = await adapter._dispatch(
                _msg("get_creature_info", {"creature_id": "ghost"})
            )
            assert out == {"creature_info": None}
        finally:
            await adapter._engine.shutdown()

    async def test_list_graphs(self):
        adapter = await _make_adapter()
        try:
            out = await adapter._dispatch(_msg("list_graphs"))
            assert len(out["graphs"]) == 1
        finally:
            await adapter._engine.shutdown()

    async def test_get_graph_known(self):
        adapter = await _make_adapter()
        try:
            lg = await adapter._dispatch(_msg("list_graphs"))
            gid = lg["graphs"][0]["graph_id"]
            out = await adapter._dispatch(_msg("get_graph", {"graph_id": gid}))
            assert out["graph"]["graph_id"] == gid
        finally:
            await adapter._engine.shutdown()

    async def test_get_graph_missing(self):
        adapter = await _make_adapter()
        try:
            out = await adapter._dispatch(
                _msg("get_graph", {"graph_id": "no-such-graph"})
            )
            assert out == {"graph": None}
        finally:
            await adapter._engine.shutdown()

    async def test_list_channels(self):
        adapter = await _make_adapter()
        try:
            lg = await adapter._dispatch(_msg("list_graphs"))
            gid = lg["graphs"][0]["graph_id"]
            out = await adapter._dispatch(_msg("list_channels", {"graph_id": gid}))
            names = {c["name"] for c in out["channels"]}
            assert "chat" in names
        finally:
            await adapter._engine.shutdown()

    async def test_list_channels_unknown_graph(self):
        adapter = await _make_adapter()
        try:
            out = await adapter._dispatch(_msg("list_channels", {"graph_id": "ghost"}))
            assert out == {"channels": []}
        finally:
            await adapter._engine.shutdown()

    async def test_creature_status(self):
        adapter = await _make_adapter()
        try:
            out = await adapter._dispatch(
                _msg("creature_status", {"creature_id": "alice"})
            )
            assert out["status"] is not None
        finally:
            await adapter._engine.shutdown()

    async def test_status_snapshot(self):
        adapter = await _make_adapter()
        try:
            out = await adapter._dispatch(_msg("status_snapshot"))
            status = out["status"]
            # The snapshot reflects the real engine topology: the running
            # flag is set and both seeded creatures appear.
            assert status["running"] is True
            assert set(status["creatures"]) == {"alice", "bob"}
            # The single graph carries both creatures and the seeded channel.
            graph = next(iter(status["graphs"].values()))
            assert set(graph["creature_ids"]) == {"alice", "bob"}
            assert "chat" in graph["channels"]
        finally:
            await adapter._engine.shutdown()


# ── lifecycle ───────────────────────────────────────────────────


class TestLifecycleOps:
    async def test_apply_recipe_persistence_is_worker_owned(self):
        adapter = await _make_adapter()
        calls = []

        async def apply(recipe, **kwargs):
            calls.append({"recipe": recipe, **kwargs})
            return adapter._engine.list_graphs()[0]

        adapter._engine.apply_recipe = apply
        try:
            out = await adapter._dispatch(
                _msg("apply_recipe", {"recipe_path": "recipe.yaml", "persist": True})
            )
            assert out["graph"]["graph_id"]
            assert calls[0]["session"] is True
            assert calls[0]["io"] != "config"

            rejected = await adapter._dispatch(
                _msg(
                    "apply_recipe",
                    {
                        "recipe_path": "recipe.yaml",
                        "session_path": "../../escape.kohakutr",
                    },
                )
            )
            assert rejected["error"]["kind"] == "invalid"
            assert len(calls) == 1
        finally:
            await adapter._engine.shutdown()

    async def test_remove_creature(self):
        adapter = await _make_adapter()
        try:
            out = await adapter._dispatch(
                _msg("remove_creature", {"creature_id": "alice"})
            )
            assert out == {}
        finally:
            await adapter._engine.shutdown()

    async def test_a_budget_is_set_and_a_line_is_removed(self):
        adapter = await _make_adapter()
        engine = adapter._engine
        try:
            alice = engine.get_creature("alice")
            for creature in engine.list_creatures():
                creature.agent.config = AgentConfig(name=creature.name)
            kid = _FakeAgent(name="kid")
            kid.config = AgentConfig(name="kid")
            await engine.add_creature(
                Creature(creature_id="kid", name="kid", agent=kid),
                graph=alice.graph_id,
                parent_creature_id="alice",
            )
            body = {"creature_id": "kid", "limits": {"limit": 0}}
            assert await adapter._dispatch(_msg("set_spawn_budget", body)) == {}
            assert engine.get_creature("kid").spawn.limit == 0
            body["limits"] = {"limit": -3}
            out = await adapter._dispatch(_msg("set_spawn_budget", body))
            assert out["error"]["kind"] == "invalid"
            out = await adapter._dispatch(
                _msg("remove_creature", {"creature_id": "alice", "subtree": True})
            )
            assert out == {}
            assert not {"alice", "kid"} & {c.creature_id for c in engine}
        finally:
            await engine.shutdown()

    async def test_the_host_hears_of_a_named_team_under_its_name(self, tmp_path):
        """A worker may end at any moment of the start; nothing brings the name later."""
        for name in ("fern", "moss"):
            (tmp_path / name).mkdir()
            (tmp_path / name / "config.yaml").write_text(f"name: {name}\n")
        recipe = tmp_path / "terrarium.yaml"
        recipe.write_text(
            "terrarium: {name: duo, creatures: [{name: fern, base_config: ./fern}, "
            "{name: moss, base_config: ./moss}]}\n"
        )
        told = []

        class Link:
            async def notify(self, *, to_node, namespace, type, body):
                told.append((type, body))

        engine = await TestTerrariumBuilder().build()
        adapter = TerrariumRuntimeAdapter(engine, _FakeNode())
        adapter._session_attacher = WorkerSessionAttacher(
            engine, Link(), session_dir=tmp_path / "worker"
        )
        try:
            body = {"recipe_path": str(recipe), "persist": True}
            out = await adapter._dispatch(
                _msg("apply_recipe", body | {"session_name": "Later"})
            )
            assert "error" not in out
            await wait_until(lambda: told, timeout=5, what="the first word")
            kind, first = told[0]
            assert kind == "meta" and first["meta"]["name"] == "Later"
        finally:
            await engine.shutdown()

    async def test_discard_recipe_removes_worker_store_and_releases_lock(
        self, tmp_path
    ):
        adapter = await _make_adapter()
        engine = adapter._engine
        graph_id = engine.list_graphs()[0].graph_id
        session_path = tmp_path / "recipe.kohakutr"
        mirror = SessionMirrorWriter(_FakeNode(), tmp_path / "mirror")
        copy = tmp_path / "mirror" / f"{graph_id}.kohakutr"
        adapter._session_attacher = WorkerSessionAttacher(
            engine, _MirrorLink(mirror), session_dir=tmp_path / "worker"
        )
        await engine.attach_session(graph_id, session_path)
        await wait_until(copy.exists, timeout=5, what="mirror")
        try:
            out = await adapter._dispatch(
                _msg("discard_recipe", {"graph_id": graph_id})
            )

            assert out == {}
            assert engine.list_creatures() == []
            assert engine.list_graphs() == []
            assert engine._session_stores == {}
            assert engine._owned_sessions == set()
            assert not session_path.exists()
            assert not session_path.with_name(session_path.name + "-wal").exists()
            assert not session_path.with_name(session_path.name + "-shm").exists()
            assert not session_path.with_name(session_path.name + ".drives").exists()
            assert not copy.exists()
            reopened = SessionStore(session_path, writer_lock=True)
            reopened.close(update_status=False)
        finally:
            await engine.shutdown()
            mirror.close()

    async def test_start_stop_creature(self):
        adapter = await _make_adapter()
        try:
            await adapter._dispatch(_msg("stop_creature", {"creature_id": "alice"}))
            await adapter._dispatch(_msg("start_creature", {"creature_id": "alice"}))
        finally:
            await adapter._engine.shutdown()

    async def test_start_unknown(self):
        adapter = await _make_adapter()
        try:
            out = await adapter._dispatch(
                _msg("start_creature", {"creature_id": "ghost"})
            )
            assert out["error"]["kind"] == "creature_not_hosted"
        finally:
            await adapter._engine.shutdown()

    async def test_add_creature_enrolls_only_when_body_asks(self, tmp_path):
        one = tmp_path / "one.yaml"
        one.write_text("name: carol\ninput: {type: none}\noutput: {type: none}\n")
        two = tmp_path / "two.yaml"
        two.write_text("name: dave\ninput: {type: none}\noutput: {type: none}\n")
        adapter = await _make_adapter()
        engine = adapter._engine
        try:
            gid = engine.list_graphs()[0].graph_id
            out = await adapter._dispatch(
                _msg(
                    "add_creature",
                    {
                        "config": {"kind": "path", "value": str(one)},
                        "graph_id": gid,
                        "llm": None,
                    },
                )
            )
            assert out["creature_info"]["graph_id"] == gid
            graph = engine.get_graph(gid)
            assert graph.member_groups == {}

            out = await adapter._dispatch(
                _msg(
                    "add_creature",
                    {
                        "config": {"kind": "path", "value": str(two)},
                        "graph_id": gid,
                        "llm": None,
                        "enroll": True,
                    },
                )
            )
            assert out["creature_info"]["graph_id"] == gid
            assert set(graph.member_groups) == graph.creature_ids
            assert len(set(graph.member_groups.values())) == 1
        finally:
            await engine.shutdown()


# ── channels ────────────────────────────────────────────────────


class TestChannelOps:
    async def test_add_channel(self):
        adapter = await _make_adapter()
        try:
            lg = await adapter._dispatch(_msg("list_graphs"))
            gid = lg["graphs"][0]["graph_id"]
            out = await adapter._dispatch(
                _msg(
                    "add_channel",
                    {"graph_id": gid, "name": "extra", "description": "d"},
                )
            )
            assert out["channel"]["name"] == "extra"
            out = await adapter._dispatch(
                _msg(
                    "update_channel",
                    {"graph_id": gid, "name": "extra", "closed": True},
                )
            )
            assert out["channel"] == {
                "name": "extra",
                "description": "d",
                "direct": False,
                "creator": None,
                "closed": True,
                "attendance": (),
                "former": [],
                "attention": None,
            }
        finally:
            await adapter._engine.shutdown()

    async def test_remove_channel(self):
        adapter = await _make_adapter()
        try:
            lg = await adapter._dispatch(_msg("list_graphs"))
            gid = lg["graphs"][0]["graph_id"]
            await adapter._dispatch(
                _msg("add_channel", {"graph_id": gid, "name": "extra"})
            )
            out = await adapter._dispatch(
                _msg("remove_channel", {"graph_id": gid, "name": "extra"})
            )
            assert "delta" in out
        finally:
            await adapter._engine.shutdown()


# ── interaction ─────────────────────────────────────────────────


class TestInjectInput:
    async def test_inject(self):
        adapter = await _make_adapter()
        try:
            out = await adapter._dispatch(
                _msg("inject_input", {"creature_id": "alice", "message": "hi"})
            )
            assert out == {}
        finally:
            await adapter._engine.shutdown()

    async def test_inject_wakes_a_stopped_creature(self):
        adapter = await _make_adapter()
        try:
            alice = adapter._engine.get_creature("alice")
            await adapter._engine.stop("alice")
            out = await adapter._dispatch(
                _msg("inject_input", {"creature_id": "alice", "message": "hi"})
            )
            assert out == {}
            assert alice.status == "idle"
            assert alice.agent.injected == [("hi", "chat")]
            assert alice.agent.start_calls == 2
        finally:
            await adapter._engine.shutdown()

    async def test_inject_unknown(self):
        adapter = await _make_adapter()
        try:
            out = await adapter._dispatch(
                _msg("inject_input", {"creature_id": "ghost", "message": "x"})
            )
            assert out["error"]["kind"] == "creature_not_hosted"
        finally:
            await adapter._engine.shutdown()


# ── shutdown ────────────────────────────────────────────────────


class TestShutdown:
    async def test_shutdown(self):
        adapter = await _make_adapter()
        out = await adapter._dispatch(_msg("shutdown"))
        assert out == {}


# ── _NotHostedHere ──────────────────────────────────────────────


class TestNotHostedHere:
    def test_is_key_error(self):
        assert issubclass(_NotHostedHere, KeyError)
