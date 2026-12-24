"""Mutation / wiring / module-catalog / identity dispatch tests for
:class:`TerrariumRuntimeAdapter`.

Companion to `test_terrarium_runtime_adapter.py` (topology / lifecycle /
channel ops); split out to keep each file under the 600-line cap. Same
harness: a real :class:`Terrarium` engine via `TestTerrariumBuilder`,
a fake `LabRegistrar`, and `creature.agent` stubbed per-op where the
test-builder's `_FakeAgent` lacks the production agent surface.
"""

from pathlib import Path
from types import SimpleNamespace

import pytest

from kohakuterrarium.core.config.types import AgentConfig, InputConfig, OutputConfig
from kohakuterrarium.laboratory._internal.app.app import AppMessage
from kohakuterrarium.laboratory.adapters.terrarium.runtime import (
    TerrariumRuntimeAdapter,
)
from kohakuterrarium.laboratory.identity_cache import IdentityCache, IdentityNotFound
from kohakuterrarium.llm.presets.store import clear_remote_presets
from kohakuterrarium.llm.profiles.backends import clear_remote_backends
from kohakuterrarium.llm.profiles.resolve import get_profile
from kohakuterrarium.modules.plugin.base import BasePlugin
from kohakuterrarium.modules.plugin.manager.manager import PluginManager
from kohakuterrarium.terrarium.engine.engine import Terrarium
from kohakuterrarium.terrarium.graph.identity import GraphIdentityError
from kohakuterrarium.terrarium.graph.manifest import MANIFEST_KEY
from kohakuterrarium.terrarium.service.remote import RemoteTerrariumService
from kohakuterrarium.terrarium.service.service import LocalTerrariumService
from kohakuterrarium.testing.terrarium import TestTerrariumBuilder


class _NamedPlugin(BasePlugin):
    """Minimal real ``BasePlugin`` — just a name — for registering into
    a real ``PluginManager`` so the adapter's ``toggle_plugin`` dispatch
    hits the genuine enable/disable surface, not an invented setter."""

    def __init__(self, name: str) -> None:
        super().__init__()
        self.name = name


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


# ── connect / disconnect ────────────────────────────────────────
# ── per-creature mutation ops ───────────────────────────────────


class TestMutationOps:
    async def test_switch_model_uses_agent_setter_when_present(self):
        adapter = await _make_adapter()
        try:
            creature = adapter._engine.get_creature("alice")
            switched = []
            creature.agent = SimpleNamespace(
                is_running=False,
                switch_model=lambda m: switched.append(m),
                config=SimpleNamespace(model="old"),
            )
            out = await adapter._dispatch(
                _msg("switch_model", {"creature_id": "alice", "model": "new"})
            )
            assert out == {"model": "new"}
            # Setter path is taken — config is NOT mutated directly.
            assert switched == ["new"]
            assert creature.agent.config.model == "old"
        finally:
            await adapter._engine.shutdown()

    async def test_switch_model_asks_the_host_for_its_present_preset(self):
        """A preset changed on the host is not served from the worker's cache."""
        host = {"provider": "acme", "name": "m", "model": "m", "max_context": 1000}
        cache = IdentityCache(None)

        async def request(op, body):
            return {"profile": dict(host)} if op == "get_profile" else {}

        cache._request = request
        adapter = await _make_adapter()
        adapter._identity_cache = cache
        seen = []
        adapter._stash_remote_preset = lambda name, profile: seen.append(
            (name, profile["max_context"])
        )
        try:
            creature = adapter._engine.get_creature("alice")
            creature.agent = SimpleNamespace(
                is_running=False,
                switch_model=lambda m: m,
                config=SimpleNamespace(model="old"),
            )
            message = _msg(
                "switch_model", {"creature_id": "alice", "model": "acme/m@speed=fast"}
            )
            await adapter._dispatch(message)
            host["max_context"] = 9000
            await adapter._dispatch(message)
            assert seen == [("acme/m", 1000), ("acme/m", 9000)]
        finally:
            await adapter._engine.shutdown()

    async def test_switch_model_falls_back_to_config_assignment(self):
        adapter = await _make_adapter()
        try:
            creature = adapter._engine.get_creature("alice")
            creature.agent = SimpleNamespace(
                is_running=False,
                switch_model=None,
                config=SimpleNamespace(model="old"),
            )
            out = await adapter._dispatch(
                _msg("switch_model", {"creature_id": "alice", "model": "new"})
            )
            assert out == {"model": "new"}
            # No callable setter → the op writes config.model directly.
            assert creature.agent.config.model == "new"
        finally:
            await adapter._engine.shutdown()

    async def test_list_plugins_returns_plugin_list(self):
        adapter = await _make_adapter()
        try:
            out = await adapter._dispatch(
                _msg("list_plugins", {"creature_id": "alice"})
            )
            assert isinstance(out["plugins"], list)
        finally:
            await adapter._engine.shutdown()

    async def test_toggle_plugin_disables_a_real_plugin(self):
        """Regression guard for B-e2e-2: the ``toggle_plugin`` dispatch
        drives the creature's real ``PluginManager`` — ``enabled=False``
        actually disables ``budget``, observable via ``is_enabled``. The
        old dispatch reached for a non-existent ``set_plugin_enabled``
        and fabricated the response."""
        adapter = await _make_adapter()
        try:
            creature = adapter._engine.get_creature("alice")
            pm = PluginManager()
            pm.register(_NamedPlugin("budget"))
            creature.agent = SimpleNamespace(is_running=False, plugins=pm)
            out = await adapter._dispatch(
                _msg(
                    "toggle_plugin",
                    {
                        "creature_id": "alice",
                        "plugin_name": "budget",
                        "enabled": False,
                    },
                )
            )
            assert out == {"plugin": "budget", "enabled": False}
            # The real manager actually flipped — not a fabricated reply.
            assert pm.is_enabled("budget") is False
        finally:
            await adapter._engine.shutdown()

    async def test_toggle_plugin_defaults_to_enabled_true(self):
        """Regression guard for B-e2e-2: with ``enabled`` omitted the
        dispatch enables the (real, currently-disabled) plugin."""
        adapter = await _make_adapter()
        try:
            creature = adapter._engine.get_creature("alice")
            pm = PluginManager()
            pm.register(_NamedPlugin("sandbox"))
            pm.disable("sandbox")
            creature.agent = SimpleNamespace(is_running=False, plugins=pm)
            out = await adapter._dispatch(
                _msg(
                    "toggle_plugin",
                    {"creature_id": "alice", "plugin_name": "sandbox"},
                )
            )
            assert out == {"plugin": "sandbox", "enabled": True}
            assert pm.is_enabled("sandbox") is True
        finally:
            await adapter._engine.shutdown()

    async def test_toggle_plugin_unknown_is_not_found(self):
        """Regression guard for B-e2e-2: toggling a plugin name the
        creature doesn't have surfaces as a ``not_found`` error, never a
        fabricated success — ``agent_toggle_plugin`` raises ``KeyError``,
        which ``_dispatch`` maps to ``{"error": {"kind": "not_found"}}``.
        """
        adapter = await _make_adapter()
        try:
            creature = adapter._engine.get_creature("alice")
            pm = PluginManager()
            pm.register(_NamedPlugin("budget"))
            creature.agent = SimpleNamespace(is_running=False, plugins=pm)
            out = await adapter._dispatch(
                _msg(
                    "toggle_plugin",
                    {"creature_id": "alice", "plugin_name": "ghost"},
                )
            )
            assert out["error"]["kind"] == "not_found"
        finally:
            await adapter._engine.shutdown()


# ── per-creature wiring ─────────────────────────────────────────


class TestWiringOps:
    async def test_wire_output_then_list_then_unwire(self):
        adapter = await _make_adapter()
        try:
            wired = await adapter._dispatch(
                _msg("wire_output", {"creature_id": "alice", "target": "bob"})
            )
            edge_id = wired["edge_id"]
            assert edge_id
            listed = await adapter._dispatch(
                _msg("list_output_wiring", {"creature_id": "alice"})
            )
            assert any(e["id"] == edge_id for e in listed["edges"])
            unwired = await adapter._dispatch(
                _msg(
                    "unwire_output",
                    {"creature_id": "alice", "edge_id": edge_id},
                )
            )
            assert unwired == {"unwired": True}
        finally:
            await adapter._engine.shutdown()

    async def test_unwire_output_sink_reports_outcome(self):
        adapter = await _make_adapter()
        try:
            creature = adapter._engine.get_creature("alice")
            # Attach a real secondary sink, then unwire it by its id.
            sink = SimpleNamespace()
            removed = []
            creature.agent = SimpleNamespace(
                is_running=False,
                output_router=SimpleNamespace(
                    _secondary_outputs=[sink],
                    remove_secondary=removed.append,
                ),
            )
            out = await adapter._dispatch(
                _msg(
                    "unwire_output_sink",
                    {"creature_id": "alice", "sink_id": f"sink_{id(sink):x}"},
                )
            )
            assert out == {"unwired": True}
            assert removed == [sink]
            # An unknown sink id reports a clean miss, not an error.
            miss = await adapter._dispatch(
                _msg(
                    "unwire_output_sink",
                    {"creature_id": "alice", "sink_id": "sink_deadbeef"},
                )
            )
            assert miss == {"unwired": False}
        finally:
            await adapter._engine.shutdown()

    async def test_list_output_wiring_swallows_engine_error(self):
        adapter = await _make_adapter()
        try:
            creature = adapter._engine.get_creature("alice")
            # The op pre-checks _require_hosted (creature exists) then
            # calls engine.list_output_wiring; if that raises, the op
            # degrades to an empty edge list rather than erroring out.
            original = adapter._engine.list_output_wiring

            def _boom(cid):
                raise RuntimeError("wiring index unavailable")

            adapter._engine.list_output_wiring = _boom
            try:
                out = await adapter._dispatch(
                    _msg("list_output_wiring", {"creature_id": "alice"})
                )
            finally:
                adapter._engine.list_output_wiring = original
            assert out == {"edges": []}
            assert creature is not None
        finally:
            await adapter._engine.shutdown()

    async def test_wire_creature_unknown_creature_is_not_found(self):
        adapter = await _make_adapter()
        try:
            lg = await adapter._dispatch(_msg("list_graphs"))
            gid = lg["graphs"][0]["graph_id"]
            # wire_creature has no _require_hosted pre-check — a missing
            # creature surfaces as a plain ``not_found`` (KeyError), NOT
            # as creature_not_hosted.
            out = await adapter._dispatch(
                _msg(
                    "wire_creature",
                    {
                        "graph_id": gid,
                        "creature_id": "ghost",
                        "channel": "chat",
                        "direction": "send",
                    },
                )
            )
            assert out["error"]["kind"] == "not_found"
        finally:
            await adapter._engine.shutdown()

    async def test_wire_creature_toggles_existing_creature(self):
        adapter = await _make_adapter()
        try:
            lg = await adapter._dispatch(_msg("list_graphs"))
            gid = lg["graphs"][0]["graph_id"]
            out = await adapter._dispatch(
                _msg(
                    "wire_creature",
                    {
                        "graph_id": gid,
                        "creature_id": "alice",
                        "channel": "chat",
                        "direction": "listen",
                        "enabled": True,
                    },
                )
            )
            # Success returns an empty body.
            assert out == {}
        finally:
            await adapter._engine.shutdown()


# ── attach policies / runtime graph ─────────────────────────────


class TestAttachAndSnapshot:
    async def test_attach_policies_lists_policy_names(self):
        adapter = await _make_adapter()
        try:
            out = await adapter._dispatch(
                _msg("attach_policies", {"creature_id": "alice"})
            )
            assert isinstance(out["policies"], list)
        finally:
            await adapter._engine.shutdown()

    async def test_session_attach_policies_lists_policy_names(self):
        adapter = await _make_adapter()
        try:
            graph_id = adapter._engine.get_creature("alice").graph_id
            out = await adapter._dispatch(
                _msg("session_attach_policies", {"session_id": graph_id})
            )
            assert out["policies"][:3] == ["log", "observer", "trace"]
            unknown = await adapter._dispatch(
                _msg("session_attach_policies", {"session_id": "ghost"})
            )
            assert unknown["error"]["kind"] == "not_found"
        finally:
            await adapter._engine.shutdown()

    async def test_runtime_graph_snapshot_stamps_node_id(self):
        adapter = await _make_adapter()
        try:
            out = await adapter._dispatch(_msg("runtime_graph_snapshot"))
            snap = out["snapshot"]
            # Every graph in the snapshot is stamped with this node's id
            # so the controller can route follow-up ops back here.
            for g in snap.get("graphs", []):
                assert g["node_id"] == "_host"
        finally:
            await adapter._engine.shutdown()


# ── module catalog + slash commands ─────────────────────────────


class TestModuleCatalogOps:
    async def test_list_modules_returns_module_list(self):
        adapter = await _make_adapter()
        try:
            out = await adapter._dispatch(
                _msg("list_modules", {"creature_id": "alice"})
            )
            assert isinstance(out["modules"], list)
        finally:
            await adapter._engine.shutdown()

    async def test_get_module_options_forwards_module_coords(self):
        adapter = await _make_adapter()
        try:
            creature = adapter._engine.get_creature("alice")
            seen = {}
            creature.agent = SimpleNamespace(is_running=False)
            import kohakuterrarium.terrarium.service.service as mod

            orig = mod._agent_get_module_options
            mod._agent_get_module_options = lambda ag, mt, mn: seen.update(
                {"type": mt, "name": mn}
            ) or {"options": {}}
            try:
                out = await adapter._dispatch(
                    _msg(
                        "get_module_options",
                        {
                            "creature_id": "alice",
                            "module_type": "trigger",
                            "module_name": "timer",
                        },
                    )
                )
            finally:
                mod._agent_get_module_options = orig
            assert out == {"options": {}}
            assert seen == {"type": "trigger", "name": "timer"}
        finally:
            await adapter._engine.shutdown()

    async def test_set_module_options_forwards_values(self):
        adapter = await _make_adapter()
        try:
            creature = adapter._engine.get_creature("alice")
            seen = {}
            creature.agent = SimpleNamespace(is_running=False)
            import kohakuterrarium.terrarium.service.service as mod

            orig = mod._agent_set_module_options
            mod._agent_set_module_options = lambda ag, mt, mn, v: seen.update(
                {"type": mt, "name": mn, "values": v}
            ) or {"ok": True}
            try:
                out = await adapter._dispatch(
                    _msg(
                        "set_module_options",
                        {
                            "creature_id": "alice",
                            "module_type": "trigger",
                            "module_name": "timer",
                            "values": {"interval": 10},
                        },
                    )
                )
            finally:
                mod._agent_set_module_options = orig
            assert out == {"ok": True}
            assert seen == {
                "type": "trigger",
                "name": "timer",
                "values": {"interval": 10},
            }
        finally:
            await adapter._engine.shutdown()

    async def test_toggle_module_awaits_async_helper(self):
        adapter = await _make_adapter()
        try:
            creature = adapter._engine.get_creature("alice")
            creature.agent = SimpleNamespace(is_running=False)
            import kohakuterrarium.terrarium.service.service as mod

            async def _toggle(ag, mt, mn, enabled=None):
                return {"enabled": False, "module": mn}

            orig = mod._agent_toggle_module
            mod._agent_toggle_module = _toggle
            try:
                out = await adapter._dispatch(
                    _msg(
                        "toggle_module",
                        {
                            "creature_id": "alice",
                            "module_type": "trigger",
                            "module_name": "timer",
                        },
                    )
                )
            finally:
                mod._agent_toggle_module = orig
            assert out == {"enabled": False, "module": "timer"}
        finally:
            await adapter._engine.shutdown()

    async def test_execute_command_normalizes_args_and_awaits(self):
        adapter = await _make_adapter()
        try:
            creature = adapter._engine.get_creature("alice")
            creature.agent = SimpleNamespace(is_running=False)
            import kohakuterrarium.laboratory.adapters.terrarium.runtime as mod

            captured = {}

            async def _exec(ag, command, args, **kwargs):
                captured["command"] = command
                captured["args"] = args
                captured["is_operator"] = kwargs.get("is_operator")
                captured["principal"] = kwargs.get("principal")
                captured["language"] = kwargs.get("language")
                return {"ran": command}

            orig = mod.agent_execute_command
            mod.agent_execute_command = _exec
            try:
                out = await adapter._dispatch(
                    _msg(
                        "execute_command",
                        {
                            "creature_id": "alice",
                            "command": "status",
                            "args": "verbose",
                            "principal": "user:7",
                            "is_operator": True,
                            "language": "de",
                        },
                        # execute_command is host-only (R1-04): a peer origin is
                        # rejected, so the trusted control message comes from _host.
                        sender="_host",
                    )
                )
            finally:
                mod.agent_execute_command = orig
            assert out == {"ran": "status"}
            # The string arg survives; host-authorized principal/operator thread.
            assert captured["command"] == "status" and captured["args"] == "verbose"
            assert captured["is_operator"] is True
            assert captured["principal"] == "user:7"
            assert captured["language"] == "de"
        finally:
            await adapter._engine.shutdown()


# ── identity pre-warm ───────────────────────────────────────────


class _RecordingIdentityCache:
    """Records which providers/profiles get pre-warmed."""

    def __init__(self, profile=None):
        self._profile = profile
        self.names = []
        self.providers: list[str] = []

    async def get_profile(self, name):
        self.names.append(name)
        return self._profile

    async def prefetch_for_provider(self, provider):
        self.providers.append(provider)


class TestPrewarmIdentity:
    async def test_prewarm_resolves_provider_from_profile(self):
        engine = await TestTerrariumBuilder().build()
        cache = _RecordingIdentityCache(profile={"provider": "openai"})
        adapter = TerrariumRuntimeAdapter(engine, _FakeNode(), identity_cache=cache)
        try:
            config = AgentConfig(name="a", llm_profile="my-profile")
            await adapter._prewarm_identity(config)
            # The profile's provider is pre-warmed.
            assert "openai" in cache.providers
        finally:
            await engine.shutdown()

    async def test_qualified_prewarm_keeps_provider_on_launch_and_switch(self):
        engine = await TestTerrariumBuilder().build()
        cache = _RecordingIdentityCache()
        adapter = TerrariumRuntimeAdapter(engine, _FakeNode(), identity_cache=cache)
        try:
            selector = "qwen/shared@thinking=on"
            config = AgentConfig(name="a", llm_profile=selector)
            await adapter._prewarm_identity(config)
            await adapter._prewarm_profile_by_selector(selector)
            assert cache.names == ["qwen/shared", "qwen/shared"]
        finally:
            await engine.shutdown()

    async def test_a_preset_the_host_deleted_is_forgotten(self):
        """A worker that used it before does not go on with its old copy."""

        class _Host(_RecordingIdentityCache):
            async def get_profile(self, name):
                if self._profile is None:
                    raise IdentityNotFound(name)
                return self._profile

        cache = _Host({"model": "m", "provider": "acme", "backend_type": "openai"})
        adapter = await _make_adapter()
        adapter._identity_cache = cache
        try:
            for selector in ("acme/fast", "acme/big"):
                await adapter._prewarm_profile_by_selector(selector)
                assert get_profile(selector) is not None
            cache._profile = None
            await adapter._prewarm_profile_by_selector("acme/fast@effort=low")
            assert get_profile("acme/fast") is None
            assert get_profile("acme/big") is not None
        finally:
            clear_remote_presets()
            clear_remote_backends()
            await adapter._engine.shutdown()

    async def test_prewarm_falls_back_to_model_prefix(self):
        engine = await TestTerrariumBuilder().build()
        cache = _RecordingIdentityCache()
        adapter = TerrariumRuntimeAdapter(engine, _FakeNode(), identity_cache=cache)
        try:
            # No explicit provider; provider derived from "openai/gpt-4o".
            config = AgentConfig(name="a", model="openai/gpt-4o")
            await adapter._prewarm_identity(config)
            assert cache.providers == ["openai"]
        finally:
            await engine.shutdown()

    async def test_prewarm_noop_without_cache(self):
        adapter = await _make_adapter()
        try:
            # No identity cache wired → _prewarm_identity returns silently.
            config = AgentConfig(name="a", llm_profile="x")
            await adapter._prewarm_identity(config)
        finally:
            await adapter._engine.shutdown()


# ── one behaviour for in-process and worker creatures ───────────


def _saved_config(name, folder):
    return AgentConfig(
        name=name,
        llm_profile="test/scripted",
        model="scripted-model",
        provider="test",
        agent_path=folder,
        system_prompt=f"You are {name}.",
        input=InputConfig(type="none"),
        output=OutputConfig(type="none"),
        tools=[],
    )


class _AdapterClient:
    """A real remote service whose requests go straight to the adapter."""

    def __init__(self, engine):
        self._adapter = TerrariumRuntimeAdapter(engine, _FakeNode("w1"))

    async def request(self, *, to_node, namespace, type, body, timeout=None):
        return await self._adapter._dispatch(_msg(type, body))


class TestSameAsTheLocalService:
    """A mutation leaves a worker's creature as the in-process service does."""

    @pytest.fixture(params=["local", "worker"])
    async def saved_pair(self, request, tmp_path):
        """(service, engine) with alice and bob in one saved graph."""
        async with Terrarium(session_dir=tmp_path / "sessions") as engine:
            alice = await engine.add_creature(
                _saved_config("alice", tmp_path), io="none", pwd=str(tmp_path)
            )
            bob = await engine.add_creature(
                _saved_config("bob", tmp_path), io="none", pwd=str(tmp_path)
            )
            await engine.connect(alice, bob, channel="chat")
            await engine.add_channel(alice.graph_id, "news")
            if request.param == "local":
                service = LocalTerrariumService(engine)
            else:
                service = RemoteTerrariumService(
                    _AdapterClient(engine), "w1", demux=None
                )
            yield service, engine, alice, bob

    @staticmethod
    def _saved(engine, creature):
        """The manifest on disk and this creature's row in it."""
        manifest = engine._session_stores[creature.graph_id].meta[MANIFEST_KEY]
        row = next(
            row
            for row in manifest["creatures"]
            if row["creature_id"] == creature.creature_id
        )
        return manifest, row

    async def test_working_dir_moves_the_saved_workspace(self, saved_pair, tmp_path):
        service, engine, alice, _bob = saved_pair
        target = tmp_path / "moved"
        target.mkdir()
        applied = await service.set_working_dir(alice.creature_id, str(target))
        assert Path(applied) == target.resolve()
        assert Path(alice.build_pwd) == target.resolve()
        assert Path(self._saved(engine, alice)[1]["pwd"]) == target.resolve()

    async def test_channel_wire_is_saved(self, saved_pair):
        service, engine, alice, _bob = saved_pair
        await service.wire_creature(alice.graph_id, alice.creature_id, "news", "listen")
        manifest, _row = self._saved(engine, alice)
        assert [alice.creature_id, "news"] in manifest["listen"]

    async def test_output_wire_is_stored_under_the_exact_id(self, saved_pair):
        service, engine, alice, bob = saved_pair
        await service.wire_output(alice.creature_id, "bob")
        (edge,) = await service.list_output_wiring(alice.creature_id)
        assert edge["to"] == bob.creature_id

    async def test_output_wire_to_nobody_is_refused(self, saved_pair):
        service, _engine, alice, _bob = saved_pair
        with pytest.raises((ValueError, GraphIdentityError), match="nobody"):
            await service.wire_output(alice.creature_id, "nobody")
        assert await service.list_output_wiring(alice.creature_id) == []

    async def test_output_wire_to_a_cluster_peer_is_kept(self, saved_pair):
        service, _engine, alice, _bob = saved_pair
        await service.wire_output(
            alice.creature_id, {"to": "peer_id"}, cluster_target=True
        )
        (edge,) = await service.list_output_wiring(alice.creature_id)
        assert edge["to"] == "peer_id"
