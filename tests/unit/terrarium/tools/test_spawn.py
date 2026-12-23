"""Unit tests for :mod:`kohakuterrarium.terrarium.tools.spawn`.

The caller's context is a ready-made fake: these tests look at what the tool
asks the engine for (model, working directory, plugin policies, task). The
limits on spawning are tested on a live engine in ``test_group_engine``.
"""

import asyncio
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

import kohakuterrarium.terrarium.child_model as child_model_mod
import kohakuterrarium.terrarium.tools.base as base_mod
import kohakuterrarium.terrarium.tools.spawn as spawn_mod
from kohakuterrarium.core.config.types import AgentConfig, SpawnConfig
from kohakuterrarium.terrarium.spawn.budget import Room
from kohakuterrarium.llm.presets.catalog import get_all_presets

# ── helpers ───────────────────────────────────────────────────


class _FakeCreature:
    def __init__(
        self,
        cid="cid-target",
        name="alice",
        graph_id="g1",
        is_privileged=False,
        is_running=False,
        parent_creature_id=None,
    ):
        self.creature_id = cid
        self.name = name
        self.graph_id = graph_id
        self.is_privileged = is_privileged
        self.is_running = is_running
        self.parent_creature_id = parent_creature_id
        self.agent = SimpleNamespace(executor=None, config=AgentConfig(name=name))
        self.generation = 1
        self.spawn = SpawnConfig()


class _FakeEngine:
    def __init__(self):
        self.add_creature = AsyncMock()
        self.remove_creature = AsyncMock()
        self.start = AsyncMock()
        self.stop = AsyncMock()
        self.connect = AsyncMock()
        self.add_channel = AsyncMock()
        self.checkpoint_graph = AsyncMock()
        self.emitted = []

    def _emit(self, event):
        self.emitted.append(event)


def _gctx(caller=None, engine=None):
    return SimpleNamespace(
        engine=engine or _FakeEngine(),
        caller=caller or _FakeCreature(cid="caller", name="root", is_privileged=True),
        graph=SimpleNamespace(graph_id="g1", creature_ids={"caller"}),
    )


def _patch_resolve(monkeypatch, gctx_value, err_value=None):
    monkeypatch.setattr(
        base_mod, "resolve_or_error", lambda ctx, **_: (gctx_value, err_value)
    )
    monkeypatch.setattr(spawn_mod, "spawn_refusal", lambda *_: "")
    monkeypatch.setattr(spawn_mod, "room_below", lambda *_: Room(1, 20, 19))


def _parse(result):
    return json.loads(result.output)


def _patch_loaded_config(monkeypatch, config=None):
    """Bypass filesystem loading while exercising spawn decisions."""
    monkeypatch.setattr(
        spawn_mod,
        "load_agent_config",
        lambda _ref: config or AgentConfig(name="kid"),
    )


# ── group_add_node ────────────────────────────────────────────


class TestGroupAddNode:
    async def test_resolve_error_propagates(self, monkeypatch):
        sentinel_err = spawn_mod.err("bad")
        _patch_resolve(monkeypatch, None, err_value=sentinel_err)
        tool = spawn_mod.GroupAddNodeTool()
        r = await tool._execute({"config_path": "x"}, context=None)
        assert r.error == "bad"

    async def test_missing_config_path(self, monkeypatch):
        _patch_resolve(monkeypatch, _gctx())
        tool = spawn_mod.GroupAddNodeTool()
        r = await tool._execute({"config_path": ""})
        assert "config_path is required" in r.error

    async def test_package_ref_passes_through_to_engine(self, monkeypatch):
        # ``@pkg/...`` refs are NOT pre-resolved by the tool — the
        # engine's config loader owns resolution (E1 chokepoint).  A
        # bad ref surfaces as the loader's typed error in the result.
        gctx = _gctx(caller=_caller_on(_preset_selector()))
        gctx.engine.add_creature.side_effect = FileNotFoundError("no pkg")
        _patch_resolve(monkeypatch, gctx)
        _patch_loaded_config(monkeypatch)
        tool = spawn_mod.GroupAddNodeTool()
        r = await tool._execute({"config_path": "@pkg/x"})
        assert "no pkg" in r.error
        # The unresolved ref reached the engine verbatim.
        assert gctx.engine.add_creature.call_args.args[0] == "@pkg/x"

    async def test_add_creature_failure(self, monkeypatch):
        gctx = _gctx()
        gctx.engine.add_creature.side_effect = RuntimeError("boom")
        _patch_resolve(monkeypatch, gctx)
        _patch_loaded_config(monkeypatch)
        tool = spawn_mod.GroupAddNodeTool()
        r = await tool._execute({"config_path": "./c"})
        assert "failed to spawn" in r.error

    async def test_success_emits_event(self, monkeypatch):
        new_creature = _FakeCreature(
            cid="cid-new", name="alice", parent_creature_id="caller"
        )
        gctx = _gctx()
        gctx.engine.add_creature.return_value = new_creature
        _patch_resolve(monkeypatch, gctx)
        _patch_loaded_config(monkeypatch)
        attached = {}
        monkeypatch.setattr(
            spawn_mod.group_hooks,
            "attach_session_store",
            AsyncMock(side_effect=lambda e, c, **kw: attached.update(kw)),
        )
        tool = spawn_mod.GroupAddNodeTool()
        r = await tool._execute({"config_path": "./c", "name": "alice", "pwd": "/wd"})
        body = _parse(r)
        assert body["creature_id"] == "cid-new"
        assert body["parent_creature_id"] == "caller"
        assert gctx.engine.emitted  # emit fired
        # A spawned member is channel-driven; its config input never boots.
        assert gctx.engine.add_creature.call_args.kwargs["io"] == "none"


# ── the first task ─────────────────────────────────────────


class TestInitialTask:
    def _child(self, **kw):
        child = _FakeCreature(**kw)
        child.agent = SimpleNamespace(executor=None, _process_event=AsyncMock())
        return child

    async def test_calls_that_name_the_config_as_before_still_work(self, monkeypatch):
        gctx = _gctx()
        gctx.engine.add_creature.return_value = self._child(name="worker")
        _patch_resolve(monkeypatch, gctx)
        _patch_loaded_config(monkeypatch)
        monkeypatch.setattr(spawn_mod.group_hooks, "attach_session_store", AsyncMock())
        r = await spawn_mod.GroupAddNodeTool()._execute({"config_ref": "./c"})
        assert not r.error, r.error
        assert gctx.engine.add_creature.call_args.args[0].name == "kid"

    async def test_spawn_links_child_without_a_channel_and_delivers_task(
        self, monkeypatch
    ):
        gctx = _gctx()
        child = self._child(cid="cid-child", name="worker", parent_creature_id="caller")
        gctx.engine.add_creature.return_value = child
        _patch_resolve(monkeypatch, gctx)
        _patch_loaded_config(monkeypatch)
        monkeypatch.setattr(spawn_mod.group_hooks, "attach_session_store", AsyncMock())
        tool = spawn_mod.GroupAddNodeTool()
        r = await tool._execute(
            {"config_path": "@pkg/creatures/worker", "task": "do the thing"}
        )
        body = _parse(r)
        assert body["creature_id"] == "cid-child"
        assert "channel" not in body
        add_kwargs = gctx.engine.add_creature.call_args.kwargs
        assert add_kwargs["io"] == "none"
        assert add_kwargs["parent_creature_id"] == gctx.caller.creature_id
        assert body["task_delivered"] is True
        gctx.engine.connect.assert_not_awaited()
        gctx.engine.add_channel.assert_not_awaited()
        # The task reached the child.
        await asyncio.sleep(0.01)
        child.agent._process_event.assert_awaited()

    async def test_spawn_without_task_delivers_nothing(self, monkeypatch):
        gctx = _gctx()
        child = self._child(cid="cid-child", name="worker")
        gctx.engine.add_creature.return_value = child
        _patch_resolve(monkeypatch, gctx)
        _patch_loaded_config(monkeypatch)
        monkeypatch.setattr(spawn_mod.group_hooks, "attach_session_store", AsyncMock())
        tool = spawn_mod.GroupAddNodeTool()
        r = await tool._execute({"config_path": "./c"})
        body = _parse(r)
        assert body["task_delivered"] is False
        await asyncio.sleep(0.01)
        child.agent._process_event.assert_not_awaited()


# ── spawned model: explicit, else config, else caller ─────────


def _preset_selector() -> str:
    provider, name = next(iter(get_all_presets()))
    return f"{provider}/{name}"


def _caller_on(identifier):
    caller = _FakeCreature(cid="caller", name="root", is_privileged=True)
    caller.agent.llm_identifier = lambda: identifier
    return caller


class TestSpawnedModel:
    async def _spawn(self, monkeypatch, caller, config=None, **args):
        gctx = _gctx(caller=caller)
        child = _FakeCreature(cid="cid-child", name="worker")
        child.agent = SimpleNamespace(executor=None, _process_event=AsyncMock())
        gctx.engine.add_creature.return_value = child
        _patch_resolve(monkeypatch, gctx)
        monkeypatch.setattr(
            spawn_mod,
            "load_agent_config",
            lambda _ref: config or AgentConfig(name="kid"),
        )
        if not getattr(monkeypatch, "_child_models_set", False):
            monkeypatch.setattr(child_model_mod, "get_child_models", lambda: {})
        monkeypatch.setattr(spawn_mod.group_hooks, "attach_session_store", AsyncMock())
        r = await spawn_mod.GroupAddNodeTool()._execute({"config_path": "./c", **args})
        assert r.error is None
        return gctx.engine.add_creature.call_args.kwargs

    async def test_caller_child_table(self, monkeypatch):
        caller = _caller_on("")
        selector = _preset_selector()
        caller.agent.config.child_models = {"default": selector}
        kwargs = await self._spawn(monkeypatch, caller)
        assert kwargs["llm"] == selector

    async def test_caller_model_is_the_fallback(self, monkeypatch):
        selector = _preset_selector()
        kwargs = await self._spawn(monkeypatch, _caller_on(selector))
        assert kwargs["llm"] == selector
        assert kwargs["fallback_llm"] == selector

    async def test_explicit_llm_is_passed_as_the_override(self, monkeypatch):
        selector = _preset_selector()
        kwargs = await self._spawn(
            monkeypatch,
            _caller_on(selector),
            llm="openai/explicit",
        )
        assert kwargs["llm"] == "openai/explicit"
        assert kwargs["fallback_llm"] == selector

    @pytest.mark.parametrize("identifier", ["", "no-such-provider/no-such-model"])
    async def test_caller_without_a_resolvable_profile_gives_no_fallback(
        self, monkeypatch, identifier
    ):
        kwargs = await self._spawn(monkeypatch, _caller_on(identifier))
        assert kwargs["fallback_llm"] is None

    async def test_caller_without_llm_identifier_gives_no_fallback(self, monkeypatch):
        kwargs = await self._spawn(monkeypatch, None)
        assert kwargs["fallback_llm"] is None

    async def test_named_entry_replaces_a_configured_model(self, monkeypatch):
        selector = _preset_selector()
        config = AgentConfig(
            name="kid",
            llm_profile="openai/from-config",
            package_config_refs=["@biome/creatures/kid"],
        )
        monkeypatch._child_models_set = True
        monkeypatch.setattr(
            child_model_mod,
            "get_child_models",
            lambda: {"@biome/creatures/kid": selector},
        )
        kwargs = await self._spawn(monkeypatch, _caller_on(selector), config=config)
        assert kwargs["llm"] == selector

    async def test_global_default_does_not_replace_a_configured_model(
        self, monkeypatch
    ):
        selector = _preset_selector()
        config = AgentConfig(name="kid", llm_profile="openai/from-config")
        monkeypatch._child_models_set = True
        monkeypatch.setattr(
            child_model_mod, "get_child_models", lambda: {"default": selector}
        )
        kwargs = await self._spawn(
            monkeypatch,
            _caller_on(selector),
            config=config,
        )
        assert kwargs["llm"] is None

    @pytest.mark.parametrize("sentinel", ["parent", "inherit", "default"])
    async def test_inherit_sentinels_still_use_the_table(self, monkeypatch, sentinel):
        selector = _preset_selector()
        monkeypatch._child_models_set = True
        monkeypatch.setattr(
            child_model_mod,
            "get_child_models",
            lambda: {"default": selector},
        )
        config = AgentConfig(name="kid", llm_profile=sentinel)
        kwargs = await self._spawn(
            monkeypatch,
            _caller_on(selector),
            config=config,
        )
        assert kwargs["llm"] == selector

    @pytest.mark.parametrize("configured", ["", "child-default", "child_default"])
    async def test_child_sentinels_use_the_nearest_package_ref(
        self, monkeypatch, configured
    ):
        parent_selector = _preset_selector()
        config = AgentConfig(
            name="kid",
            llm_profile=configured,
            package_config_refs=[
                "@biome/creatures/swe",
                "@biome/creatures/general",
            ],
        )
        monkeypatch._child_models_set = True
        monkeypatch.setattr(
            child_model_mod,
            "get_child_models",
            lambda: {
                "@biome/creatures/general": parent_selector,
                "default": "openai/global-child",
            },
        )
        monkeypatch.setattr(child_model_mod, "selector_resolves", lambda selector: True)
        kwargs = await self._spawn(
            monkeypatch,
            _caller_on(_preset_selector()),
            config=config,
        )
        assert kwargs["llm"] == parent_selector

    async def test_global_child_default_is_used_without_a_package_hit(
        self, monkeypatch
    ):
        global_selector = _preset_selector()
        monkeypatch._child_models_set = True
        monkeypatch.setattr(
            child_model_mod,
            "get_child_models",
            lambda: {"default": global_selector},
        )
        monkeypatch.setattr(child_model_mod, "selector_resolves", lambda _s: True)
        kwargs = await self._spawn(
            monkeypatch,
            _caller_on(_preset_selector()),
        )
        assert kwargs["llm"] == global_selector

    async def test_unresolvable_table_selector_falls_back_to_the_caller(
        self, monkeypatch
    ):
        selector = _preset_selector()
        monkeypatch._child_models_set = True
        monkeypatch.setattr(
            child_model_mod,
            "get_child_models",
            lambda: {"default": "missing/model"},
        )
        gctx = _gctx(caller=_caller_on(selector))
        child = _FakeCreature(cid="cid-child", name="worker")
        child.agent = SimpleNamespace(executor=None, _process_event=AsyncMock())
        gctx.engine.add_creature.return_value = child
        _patch_resolve(monkeypatch, gctx)
        monkeypatch.setattr(
            spawn_mod,
            "load_agent_config",
            lambda _ref: AgentConfig(name="kid"),
        )
        monkeypatch.setattr(spawn_mod.group_hooks, "attach_session_store", AsyncMock())
        result = await spawn_mod.GroupAddNodeTool()._execute({"config_path": "./c"})
        body = _parse(result)
        assert body["llm"] == selector
        assert body["llm_source"] == "caller"
        assert body["llm_fallback_from"] == "missing/model"

    async def test_unavailable_table_and_caller_use_the_global_default(
        self, monkeypatch
    ):
        monkeypatch._child_models_set = True
        monkeypatch.setattr(
            child_model_mod,
            "get_child_models",
            lambda: {"default": "missing/model"},
        )
        kwargs = await self._spawn(monkeypatch, None)
        assert kwargs["llm"] is None
        assert kwargs["fallback_llm"] is None

    async def test_child_sentinel_does_not_fail_when_table_and_caller_are_unavailable(
        self, monkeypatch
    ):
        seen = []

        async def add_creature(*_args, **kwargs):
            seen.append(kwargs)
            child = _FakeCreature(cid="cid-child", name="worker")
            child.config = AgentConfig(name="kid", llm_profile="")
            child.agent = SimpleNamespace(executor=None, _process_event=AsyncMock())
            return child

        gctx = _gctx(caller=None)
        gctx.engine.add_creature.side_effect = add_creature
        _patch_resolve(monkeypatch, gctx)
        loaded = AgentConfig(name="kid", llm_profile="child-default")
        _patch_loaded_config(monkeypatch, loaded)
        monkeypatch._child_models_set = True
        monkeypatch.setattr(
            child_model_mod,
            "get_child_models",
            lambda: {"default": "missing/model"},
        )
        monkeypatch.setattr(child_model_mod, "selector_resolves", lambda _s: False)
        monkeypatch.setattr(spawn_mod.group_hooks, "attach_session_store", AsyncMock())
        result = await spawn_mod.GroupAddNodeTool()._execute({"config_path": "./c"})
        assert result.error is None
        assert seen[0]["llm"] is None
        assert seen[0]["fallback_llm"] is None
        assert loaded.llm_profile == ""
        assert loaded.model == ""

    async def test_spawn_result_records_model_provenance(self, monkeypatch):
        selector = _preset_selector()
        gctx = _gctx(caller=_caller_on(selector))
        child = _FakeCreature(cid="cid-child", name="worker")
        child.agent = SimpleNamespace(executor=None, _process_event=AsyncMock())
        gctx.engine.add_creature.return_value = child
        _patch_resolve(monkeypatch, gctx)
        monkeypatch.setattr(
            spawn_mod,
            "load_agent_config",
            lambda _ref: AgentConfig(name="kid"),
        )
        monkeypatch.setattr(child_model_mod, "get_child_models", lambda: {})
        monkeypatch.setattr(spawn_mod.group_hooks, "attach_session_store", AsyncMock())
        result = await spawn_mod.GroupAddNodeTool()._execute({"config_path": "./c"})
        body = _parse(result)
        assert body["llm"] == selector
        assert body["llm_source"] == "caller"
        assert body["llm_fallback_from"] == ""


# ── _caller_pwd ──────────────────────────────────────────────


class TestCallerPwd:
    def test_no_executor(self):
        gctx = _gctx()
        assert spawn_mod._caller_pwd(gctx) == ""

    def test_with_executor(self):
        c = _FakeCreature()
        c.agent = SimpleNamespace(executor=SimpleNamespace(_working_dir="/wd"))
        gctx = _gctx(caller=c)
        assert spawn_mod._caller_pwd(gctx) == "/wd"

    def test_with_executor_no_wd(self):
        c = _FakeCreature()
        c.agent = SimpleNamespace(executor=SimpleNamespace(_working_dir=None))
        gctx = _gctx(caller=c)
        assert spawn_mod._caller_pwd(gctx) == ""


class TestSpawnInheritsPluginPolicies:
    def _spawned(self, monkeypatch, gctx):
        child = _FakeCreature(cid="cid-child", name="worker")
        child.agent = SimpleNamespace(executor=None, _process_event=AsyncMock())
        gctx.engine.add_creature.return_value = child
        _patch_resolve(monkeypatch, gctx)
        _patch_loaded_config(monkeypatch)
        monkeypatch.setattr(spawn_mod.group_hooks, "attach_session_store", AsyncMock())
        return child

    async def test_a_refused_workspace_spawns_nothing(self, monkeypatch):
        gctx = _gctx()
        self._spawned(monkeypatch, gctx)
        monkeypatch.setattr(
            spawn_mod,
            "child_workspace_refusal",
            lambda agent, pwd: f"sandbox: {pwd} is outside",
        )
        r = await spawn_mod.GroupAddNodeTool()._execute(
            {"config_path": "./c", "pwd": "/elsewhere"}
        )
        where = str(Path("/elsewhere").resolve())
        assert r.error == (
            f"cannot spawn a creature in {where!r}: sandbox: {where} is outside"
        )
        gctx.engine.add_creature.assert_not_awaited()

    async def test_the_child_takes_the_callers_policies(self, monkeypatch):
        gctx = _gctx()
        child = self._spawned(monkeypatch, gctx)
        inherit = AsyncMock(return_value=["sandbox"])
        monkeypatch.setattr(spawn_mod, "inherit_plugin_options", inherit)
        r = await spawn_mod.GroupAddNodeTool()._execute({"config_path": "./c"})
        assert not r.error, r.error
        inherit.assert_awaited_once_with(gctx.caller.agent, child.agent, "")
        assert gctx.engine.add_creature.call_args.kwargs["start"] is False
        gctx.engine.start.assert_awaited_once_with(child)
        gctx.engine.remove_creature.assert_not_awaited()

    async def test_a_child_that_cannot_take_them_is_removed(self, monkeypatch):
        gctx = _gctx()
        child = self._spawned(monkeypatch, gctx)
        monkeypatch.setattr(
            spawn_mod,
            "inherit_plugin_options",
            AsyncMock(side_effect=KeyError("no 'sandbox' plugin")),
        )
        r = await spawn_mod.GroupAddNodeTool()._execute(
            {"config_path": "./c", "task": "go"}
        )
        assert "could not take its parent's plugin policies and was removed" in r.error
        gctx.engine.remove_creature.assert_awaited_once_with(child, split=False)
        gctx.engine.start.assert_not_awaited()
        child.agent._process_event.assert_not_awaited()
        assert gctx.engine.emitted == []

    async def test_the_working_directory_is_resolved_once_for_check_and_spawn(
        self, monkeypatch, tmp_path
    ):
        gctx = _gctx()
        self._spawned(monkeypatch, gctx)
        gctx.caller.agent.executor = SimpleNamespace(_working_dir=tmp_path / "lead")
        judged = []
        monkeypatch.setattr(
            spawn_mod,
            "child_workspace_refusal",
            lambda agent, pwd: judged.append(pwd),
        )
        inherit = AsyncMock(return_value=[])
        monkeypatch.setattr(spawn_mod, "inherit_plugin_options", inherit)
        r = await spawn_mod.GroupAddNodeTool()._execute(
            {"config_path": "./c", "pwd": "../other/./x"}
        )
        assert not r.error, r.error
        expected = str((tmp_path / "other" / "x").resolve())
        assert judged == [expected]
        assert gctx.engine.add_creature.call_args.kwargs["pwd"] == expected
        assert inherit.await_args.args[2] == expected
