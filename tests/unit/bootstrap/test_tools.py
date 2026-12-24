"""Unit tests for :mod:`kohakuterrarium.bootstrap.tools`."""

import textwrap

import pytest

from kohakuterrarium.bootstrap.tools import (
    config_tool_origin,
    create_tool,
    init_tools,
)
from kohakuterrarium.builtins.tools.web import missing
from kohakuterrarium.core.config.types import (
    AgentConfig,
    ToolConfigItem,
)
from kohakuterrarium.core.loader import ModuleLoader
from kohakuterrarium.core.registry import Registry
from kohakuterrarium.errors import ConfigError
from kohakuterrarium.modules.tool.origin import ToolOrigin
from kohakuterrarium.packages import locations as loc_mod

# ── create_tool: builtin ────────────────────────────────────────


class TestCreateToolBuiltin:
    def test_replay_override_is_a_framework_option(self):
        cfg = ToolConfigItem(name="image_gen", options={"request_replay": "forbid"})
        tool = create_tool(cfg, None, strict=True)
        assert tool.config.request_replay == "forbid"
        assert "request_replay" not in tool.config.extra

    def test_invalid_replay_override_is_rejected(self):
        cfg = ToolConfigItem(name="image_gen", options={"request_replay": "maybe"})
        with pytest.raises(ConfigError, match="request_replay"):
            create_tool(cfg, None, strict=True)

    def test_lenient_web_search_keeps_unavailable_config_editable(self, monkeypatch):
        monkeypatch.setattr(missing, "has_api_key", lambda provider: False)
        cfg = ToolConfigItem(
            name="web_search",
            type="builtin",
            options={"backend": "deepseek"},
        )

        tool = create_tool(cfg, loader=None, strict=False)

        assert tool is not None
        assert tool.backend == "deepseek"


# ── create_tool: custom/package ─────────────────────────────────


class TestCreateToolCustom:

    def test_load_failure_returns_none(self, tmp_path):
        loader = ModuleLoader(agent_path=tmp_path)
        cfg = ToolConfigItem(
            name="x",
            type="custom",
            module="nope/missing.py",
            class_name="X",
        )
        assert create_tool(cfg, loader=loader) is None

    @pytest.mark.parametrize("policy", [None, "allow", "forbid"])
    def test_load_success(self, tmp_path, policy):
        custom = tmp_path / "custom"
        custom.mkdir()
        (custom / "my_tool.py").write_text(textwrap.dedent("""
                from kohakuterrarium.modules.tool.base import BaseTool, ToolResult

                class MyTool(BaseTool):
                    @property
                    def tool_name(self):
                        return "my_tool"

                    @property
                    def description(self):
                        return "my tool"

                    async def _execute(self, args, **kwargs):
                        return ToolResult(output="x")
                """))
        loader = ModuleLoader(agent_path=tmp_path)
        cfg = ToolConfigItem(
            name="my_tool",
            type="custom",
            module="custom/my_tool.py",
            class_name="MyTool",
            options={} if policy is None else {"request_replay": policy},
            doc_mode="full",
        )
        tool = create_tool(cfg, loader=loader)
        assert tool is not None
        assert tool.tool_name == "my_tool"
        assert tool.config.doc_mode == "full"
        assert tool.config.request_replay == policy


# ── init_tools ──────────────────────────────────────────────────


class TestInitTools:

    @pytest.mark.parametrize(
        ("listed", "memory", "expected"),
        [
            ([], {}, ["memory"]),
            (["memory"], {}, ["memory"]),
            (["scratchpad"], {"embedding": {}}, ["scratchpad"]),
            ([], {"enabled": False}, []),
            (["memory"], {"enabled": False}, ["memory"]),
        ],
    )
    def test_every_creature_gets_a_memory_unless_told_otherwise(
        self, listed, memory, expected
    ):
        registry = Registry()
        tools = [ToolConfigItem(name=name) for name in listed]
        init_tools(AgentConfig(name="t", tools=tools, memory=memory), registry, None)
        assert registry.list_tools() == expected
        for name in expected:
            assert registry.get_origin(name).kind == "builtin"

    @pytest.mark.parametrize(
        "listed",
        [["show_app"], ["canvas_image"], ["show_app", "canvas_image"], ["canvas"] * 2],
    )
    def test_former_names_of_canvas_are_one_tool(self, listed):
        registry = Registry()
        tools = [ToolConfigItem(name=name) for name in listed]
        tools[-1].options = {"max_document_kb": 7}
        config = AgentConfig(name="t", tools=tools, memory={"enabled": False})
        init_tools(config, registry, None)
        assert registry.list_tools() == ["canvas"]
        tool = registry.get_tool("canvas")
        assert tool.requires_renderers == frozenset()
        assert tool.max_document_bytes == 7 * 1024

    def test_registered_tools_carry_their_config_origin(self, tmp_path):
        custom = tmp_path / "custom"
        custom.mkdir()
        (custom / "my_tool.py").write_text(textwrap.dedent("""
                from kohakuterrarium.modules.tool.base import BaseTool, ToolResult

                class MyTool(BaseTool):
                    @property
                    def tool_name(self):
                        return "my_tool"

                    @property
                    def description(self):
                        return "my tool"

                    async def _execute(self, args, **kwargs):
                        return ToolResult(output="x")
                """))
        cfg = AgentConfig(
            name="local-agent",
            agent_path=tmp_path,
            tools=[
                ToolConfigItem(name="bash", type="builtin"),
                ToolConfigItem(
                    name="my_tool",
                    type="custom",
                    module="custom/my_tool.py",
                    class_name="MyTool",
                ),
            ],
        )
        reg = Registry()
        init_tools(cfg, reg, loader=ModuleLoader(agent_path=tmp_path))
        assert reg.get_origin("bash") == ToolOrigin("builtin")
        assert reg.get_origin("my_tool") == ToolOrigin("custom", "local-agent")


# ── config_tool_origin ──────────────────────────────────────────


@pytest.fixture
def pkg_dir(tmp_path, monkeypatch):
    d = tmp_path / "packages"
    d.mkdir()
    monkeypatch.setattr(loc_mod, "PACKAGES_DIR", d)
    return d


class TestConfigToolOrigin:
    def _origin(self, item, agent_path=None, name="creature-a"):
        return config_tool_origin(item, AgentConfig(name=name, agent_path=agent_path))

    def test_builtin_and_trigger_tools_are_builtin(self):
        assert self._origin(ToolConfigItem(name="bash")).label == "builtin"
        assert (
            self._origin(ToolConfigItem(name="add_timer", type="trigger")).label
            == "builtin"
        )

    def test_package_module_shipped_by_an_installed_package(self, pkg_dir):
        (pkg_dir / "kt-biome" / "kt_biome").mkdir(parents=True)
        item = ToolConfigItem(
            name="t", type="package", module="kt_biome.tools.t", class_name="T"
        )
        assert self._origin(item) == ToolOrigin("package", "kt-biome")

    def test_package_module_no_package_claims_uses_its_top_module(self, pkg_dir):
        item = ToolConfigItem(
            name="t", type="package", module="thirdparty.tools", class_name="T"
        )
        assert self._origin(item).label == "package:thirdparty"

    def test_custom_package_reference(self, pkg_dir):
        item = ToolConfigItem(
            name="t", type="custom", module="@kt-biome/tools/t.py", class_name="T"
        )
        assert self._origin(item).label == "package:kt-biome"

    def test_custom_file_inside_an_installed_package(self, pkg_dir):
        creature = pkg_dir / "kt-biome" / "creatures" / "swe"
        creature.mkdir(parents=True)
        item = ToolConfigItem(
            name="t", type="custom", module="custom/t.py", class_name="T"
        )
        assert self._origin(item, agent_path=creature).label == "package:kt-biome"

    def test_custom_file_outside_packages_is_custom(self, pkg_dir, tmp_path):
        folder = tmp_path / "mine"
        folder.mkdir()
        item = ToolConfigItem(
            name="t", type="custom", module="custom/t.py", class_name="T"
        )
        assert self._origin(item, agent_path=folder).label == "custom:creature-a"
        absolute = ToolConfigItem(
            name="t", type="custom", module=str(folder / "t.py"), class_name="T"
        )
        assert self._origin(absolute).label == "custom:creature-a"

    def test_custom_without_location_is_custom(self, pkg_dir):
        no_path = ToolConfigItem(name="t", type="custom", module="t.py")
        assert self._origin(no_path).label == "custom:creature-a"
        no_module = ToolConfigItem(name="t", type="custom")
        assert self._origin(no_module).label == "custom:creature-a"
        local_ref = ToolConfigItem(name="t", type="custom", module="@/tools/t.py")
        assert self._origin(local_ref).label == "custom:creature-a"


class TestStrictMode:
    """E4: strict raises ConfigError instead of warn-skipping."""

    @pytest.mark.parametrize(
        "entry,says",
        [
            (dict(name="definitely_no_tool"), "Unknown built-in tool"),
            (dict(name="x", type="not_a_real_type"), "Unknown tool type"),
            (dict(name="x", type="custom"), "missing"),
            (dict(name="bash", options={"timeout": "soon"}), "Invalid config value"),
            (dict(name="bash", options={"timeout": -1}), "Invalid config value"),
            (dict(name="bash", options={"max_output": "x"}), "Invalid config value"),
            (dict(name="bash", options={"max_output": -1}), "Invalid config value"),
        ],
    )
    def test_a_tool_that_cannot_be_made_is_left_out_or_an_error(self, entry, says):
        item = ToolConfigItem(**entry)
        assert create_tool(item, loader=None) is None
        with pytest.raises(ConfigError, match=says):
            create_tool(item, loader=None, strict=True)

    def test_an_option_that_is_wrong_is_an_error_and_a_missing_key_is_not(
        self, monkeypatch
    ):
        monkeypatch.setattr(missing, "has_api_key", lambda provider: False)
        item = ToolConfigItem(name="web_search", options={"backend": "deepseek"})
        assert create_tool(item, loader=None, strict=True).backend == "deepseek"
        item = ToolConfigItem(name="web_search", options={"backend": "no-such"})
        with pytest.raises(ConfigError, match="web_search"):
            create_tool(item, loader=None, strict=True)
