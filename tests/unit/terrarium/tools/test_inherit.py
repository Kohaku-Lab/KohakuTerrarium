"""Unit tests for :mod:`kohakuterrarium.terrarium.tools.inherit`."""

import json
from types import SimpleNamespace

import pytest

from kohakuterrarium.builtins.plugins.sandbox import roots
from kohakuterrarium.builtins.plugins.sandbox.plugin import SandboxPlugin
from kohakuterrarium.core.agent.tools.plugin_options import PluginOptions
from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.modules.plugin.base import BasePlugin, PluginLockedError
from kohakuterrarium.modules.plugin.manager.manager import PluginManager
from kohakuterrarium.terrarium.tools.inherit import (
    child_workspace_refusal,
    inherit_plugin_options,
)


class _Quiet(BasePlugin):
    name = "quiet"


def _agent(name, *plugins, disabled=(), config_plugins=()):
    manager = PluginManager()
    for plugin in plugins:
        manager.register(plugin)
    for plugin_name in disabled:
        manager.disable(plugin_name)
    agent = SimpleNamespace(
        plugins=manager,
        config=AgentConfig(name=name, plugins=list(config_plugins)),
        session_store=SimpleNamespace(state={}),
    )
    agent.plugin_options = PluginOptions(agent)
    return agent


def _sandbox_of(agent):
    return agent.plugins.get_plugin("sandbox")


class TestInheritPluginOptions:
    async def test_the_child_runs_the_parents_sandbox(self):
        parent = _agent(
            "lead", SandboxPlugin(fs_write_allow=["~/.ssh/sockets"], locked=True)
        )
        child = _agent("kid", SandboxPlugin(), _Quiet())

        assert await inherit_plugin_options(parent, child) == ["sandbox"]

        assert _sandbox_of(child).options == _sandbox_of(parent).options
        assert _sandbox_of(child).refuses_disable() is True
        saved = child.session_store.state["kid:plugin_options"]["sandbox"]
        assert saved["fs_write_allow"] == ["~/.ssh/sockets"]
        assert saved["locked"] is True

    async def test_a_sandbox_the_child_had_off_is_switched_on(self):
        parent = _agent("lead", SandboxPlugin())
        child = _agent("kid", SandboxPlugin(), disabled=["sandbox"])

        await inherit_plugin_options(parent, child)

        assert child.plugins.is_enabled("sandbox") is True
        selection = [v for k, v in child.session_store.state.items() if "plugin" in k]
        assert any("sandbox" in json.dumps(value) for value in selection)

    async def test_the_childs_config_tightens_what_it_inherits(self):
        parent = _agent("lead", SandboxPlugin())
        spec = {"name": "sandbox", "options": {"network": "deny", "fs_write": "broad"}}
        child = _agent(
            "kid",
            SandboxPlugin(network="deny", fs_write="broad"),
            config_plugins=[spec],
        )

        await inherit_plugin_options(parent, child)

        options = _sandbox_of(child).options
        assert options["network"] == "deny"
        assert options["fs_write"] == "workspace"

    async def test_a_parent_without_a_sandbox_passes_nothing(self):
        child = _agent("kid", SandboxPlugin(fs_write="broad"))
        before = dict(_sandbox_of(child).options)

        off = _agent("lead", SandboxPlugin(), disabled=["sandbox"])
        assert await inherit_plugin_options(off, child) == []
        assert await inherit_plugin_options(_agent("lead"), child) == []
        assert await inherit_plugin_options(SimpleNamespace(), child) == []

        assert _sandbox_of(child).options == before
        assert child.session_store.state == {}

    async def test_a_child_that_cannot_run_the_plugin_is_an_error(self):
        parent = _agent("lead", SandboxPlugin())
        with pytest.raises(KeyError, match="no 'sandbox' plugin"):
            await inherit_plugin_options(parent, _agent("kid", _Quiet()))
        with pytest.raises(KeyError, match="no 'sandbox' plugin"):
            await inherit_plugin_options(parent, SimpleNamespace())

    async def test_a_child_locked_by_its_own_config_refuses_other_options(self):
        parent = _agent("lead", SandboxPlugin(fs_deny=["~/secret"]))
        child = _agent("kid", SandboxPlugin(locked=True))
        with pytest.raises(PluginLockedError):
            await inherit_plugin_options(parent, child)


class TestChildWorkspaceRefusal:
    def test_a_folder_the_parent_cannot_write_is_refused(self, tmp_path, monkeypatch):
        monkeypatch.setattr(roots, "temp_roots", lambda: [])
        work = tmp_path / "work"
        work.mkdir()
        sandbox = SandboxPlugin()
        sandbox._context = SimpleNamespace(working_dir=work, host_agent=None)
        parent = _agent("lead", _Quiet(), sandbox)

        assert child_workspace_refusal(parent, str(work / "sub")) is None
        refusal = child_workspace_refusal(parent, str(tmp_path / "other"))
        assert refusal.startswith("sandbox: path is outside working directory")

    def test_no_sandbox_or_no_folder_refuses_nothing(self, tmp_path):
        assert child_workspace_refusal(_agent("lead", _Quiet()), str(tmp_path)) is None
        assert child_workspace_refusal(SimpleNamespace(), str(tmp_path)) is None
        assert child_workspace_refusal(_agent("lead", SandboxPlugin()), "") is None
