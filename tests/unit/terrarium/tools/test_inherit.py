"""Unit tests for :mod:`kohakuterrarium.terrarium.tools.inherit`."""

import json
from types import SimpleNamespace

import pytest

from kohakuterrarium.builtins.plugins.permgate.plugin import PermGatePlugin
from kohakuterrarium.builtins.plugins.sandbox import roots
from kohakuterrarium.builtins.plugins.sandbox.plugin import SandboxPlugin
from kohakuterrarium.core.agent.tools.plugin_options import PluginOptions
from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.modules.plugin.base import BasePlugin, PluginLockedError
from kohakuterrarium.modules.plugin.manager.manager import PluginManager
from kohakuterrarium.terrarium.tools.inherit import (
    child_working_dir,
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

        assert await inherit_plugin_options(parent, child, "/kid") == ["sandbox"]

        assert _sandbox_of(child).options == _sandbox_of(parent).options
        assert _sandbox_of(child).refuses_disable() is True
        saved = child.session_store.state["kid:plugin_options"]["sandbox"]
        assert saved["fs_write_allow"] == ["~/.ssh/sockets"]
        assert saved["locked"] is True

    async def test_a_sandbox_the_child_had_off_is_switched_on(self):
        parent = _agent("lead", SandboxPlugin())
        child = _agent("kid", SandboxPlugin(), disabled=["sandbox"])

        await inherit_plugin_options(parent, child, "/kid")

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

        await inherit_plugin_options(parent, child, "/kid")

        options = _sandbox_of(child).options
        assert options["network"] == "deny"
        assert options["fs_write"] == "workspace"

    async def test_the_child_asks_where_its_parent_or_its_own_config_asks(self):
        parent = _agent("lead", PermGatePlugin(gated_tools=["bash"], timeout_s=60))
        parent.plugins.get_plugin("permgate")._session_approvals.add("bash")

        plain = _agent("kid", PermGatePlugin(), disabled=["permgate"])
        assert await inherit_plugin_options(parent, plain, "/kid") == ["permgate"]
        gate = plain.plugins.get_plugin("permgate")
        assert plain.plugins.is_enabled("permgate") is True
        assert gate._gates_tool("bash") and not gate._gates_tool("read")
        assert gate.options["timeout_s"] == 60
        assert gate._session_approvals == set(), "approved for the parent only"

        # A gate listed without options asks about every tool, and stays so.
        strict = _agent("kid", PermGatePlugin(), config_plugins=[{"name": "permgate"}])
        await inherit_plugin_options(parent, strict, "/kid")
        assert strict.plugins.get_plugin("permgate")._gates_tool("read")

    async def test_a_parent_without_a_sandbox_passes_nothing(self):
        child = _agent("kid", SandboxPlugin(fs_write="broad"))
        before = dict(_sandbox_of(child).options)

        off = _agent("lead", SandboxPlugin(), disabled=["sandbox"])
        assert await inherit_plugin_options(off, child, "/kid") == []
        assert await inherit_plugin_options(_agent("lead"), child, "/kid") == []
        assert await inherit_plugin_options(SimpleNamespace(), child, "/kid") == []

        assert _sandbox_of(child).options == before
        assert child.session_store.state == {}

    async def test_a_child_that_cannot_run_the_plugin_is_an_error(self):
        parent = _agent("lead", SandboxPlugin())
        with pytest.raises(KeyError, match="no 'sandbox' plugin"):
            await inherit_plugin_options(parent, _agent("kid", _Quiet()), "/kid")
        with pytest.raises(KeyError, match="no 'sandbox' plugin"):
            await inherit_plugin_options(parent, SimpleNamespace(), "/kid")

    async def test_a_child_locked_by_its_own_config_refuses_other_options(self):
        parent = _agent("lead", SandboxPlugin(fs_deny=["~/secret"]))
        child = _agent("kid", SandboxPlugin(locked=True))
        with pytest.raises(PluginLockedError):
            await inherit_plugin_options(parent, child, "/kid")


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

    def test_a_folder_naming_a_variable_is_refused_whoever_judges(self, tmp_path):
        refusal = child_workspace_refusal(_agent("lead", _Quiet()), "/work/$HOME")
        assert refusal == "a working directory may not contain '$'"

    def test_no_sandbox_or_no_folder_refuses_nothing(self, tmp_path):
        assert child_workspace_refusal(_agent("lead", _Quiet()), str(tmp_path)) is None
        assert child_workspace_refusal(SimpleNamespace(), str(tmp_path)) is None
        assert child_workspace_refusal(_agent("lead", SandboxPlugin()), "") is None


class TestChildWorkingDir:
    def test_a_relative_folder_is_taken_from_the_parents(self, tmp_path):
        (tmp_path / "lead").mkdir()
        lead = str(tmp_path / "lead")
        real = tmp_path.resolve()
        assert child_working_dir(lead, "sub") == str(real / "lead" / "sub")
        assert child_working_dir(lead, "../other") == str(real / "other")
        assert child_working_dir(lead, str(tmp_path / "abs")) == str(real / "abs")
        assert child_working_dir(lead, "") == ""

    def test_an_environment_variable_is_never_expanded(self, tmp_path, monkeypatch):
        monkeypatch.setenv("KT_TEST_SECRET", "/leaked/value")
        got = child_working_dir(str(tmp_path), "$KT_TEST_SECRET")
        assert "leaked" not in got
        assert got == str(tmp_path.resolve() / "$KT_TEST_SECRET")

    def test_a_symlink_is_resolved_before_anyone_judges_it(self, tmp_path):
        target = tmp_path / "target"
        target.mkdir()
        link = tmp_path / "lead" / "link"
        link.parent.mkdir()
        try:
            link.symlink_to(target, target_is_directory=True)
        except OSError:
            pytest.skip("symlinks unavailable")
        assert child_working_dir(str(link.parent), "link") == str(target.resolve())
