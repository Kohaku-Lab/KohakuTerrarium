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

    async def test_every_question_has_the_same_answer(self, tmp_path):
        config = _saved_config("alice", tmp_path)
        config.plugins = [
            {"name": "budget", "options": {"turn_budget": {"soft": 5, "hard": 9}}}
        ]
        async with Terrarium() as engine:
            alice = await engine.add_creature(config, io="none", pwd=str(tmp_path))
            await engine.add_channel(alice.graph_id, "news", "What is new")
            here = LocalTerrariumService(engine)
            there = RemoteTerrariumService(_AdapterClient(engine), "w1", demux=None)
            of_alice = [
                "get_env",
                "get_system_prompt",
                "get_working_dir",
                "get_scratchpad",
                "list_triggers",
                "list_plugins",
                "list_modules",
                "list_jobs",
                "list_output_wiring",
                "chat_branches",
                "attach_policies",
                "native_tool_inventory",
                "get_native_tool_options",
                "creature_status",
            ]
            questions = [(name, (alice.creature_id,)) for name in of_alice]
            budget = (alice.creature_id, "plugin", "budget")
            questions += [
                ("list_channels", (alice.graph_id,)),
                ("session_attach_policies", (alice.graph_id,)),
                ("get_module_options", budget),
                (
                    "set_module_options",
                    (*budget, {"turn_budget": {"soft": 2, "hard": 3}}),
                ),
                ("stop_job", (alice.creature_id, "no job")),
                ("promote_job", (alice.creature_id, "no job")),
                ("unwire_output_sink", (alice.creature_id, "sink_none")),
            ]
            for name, asked in questions:
                expected = await getattr(here, name)(*asked)
                answer = await getattr(there, name)(*asked)
                assert (name, answer) == (name, expected)
            for name in ("get_system_prompt", "list_plugins", "list_modules"):
                assert await getattr(there, name)(alice.creature_id)
            off = await there.toggle_module(*budget)
            assert off["enabled"] is False
            plugins = await here.list_plugins(alice.creature_id)
            enabled = {one["name"]: one["enabled"] for one in plugins}
            assert enabled["budget"] is False
