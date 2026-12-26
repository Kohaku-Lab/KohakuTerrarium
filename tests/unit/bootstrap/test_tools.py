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

    def test_a_tool_of_the_creature_has_its_name_its_settings_and_its_origin(
        self, tmp_path
    ):
        (tmp_path / "my_tool.py").write_text(textwrap.dedent("""
                from kohakuterrarium.modules.tool.base import BaseTool, ToolResult

                class MyTool(BaseTool):
                    tool_name, description = "my_tool", "my tool"

                    async def _execute(self, args, **kwargs):
                        return ToolResult(output="x")
                """))
        item = ToolConfigItem(
            name="my_tool",
            type="custom",
            module="my_tool.py",
            class_name="MyTool",
            options={"request_replay": "forbid"},
            doc_mode="full",
        )
        config = AgentConfig(name="ann", agent_path=tmp_path, tools=[item])
        registry = Registry()
        init_tools(config, registry, loader=ModuleLoader(agent_path=tmp_path))
        assert registry.get_origin("my_tool") == ToolOrigin("custom", "ann")
        settings = registry.get_tool("my_tool").config
        assert (settings.doc_mode, settings.request_replay) == ("full", "forbid")


# ── config_tool_origin ──────────────────────────────────────────


@pytest.mark.parametrize(
    "kind, module, folder, label",
    [
        ("builtin", None, None, "builtin"),
        ("trigger", None, None, "builtin"),
        # The package that is installed, else the first part of the module.
        ("package", "kt_biome.tools.t", None, "package:kt-biome"),
        ("package", "thirdparty.tools", None, "package:thirdparty"),
        ("custom", "@kt-biome/tools/t.py", None, "package:kt-biome"),
        (
            "custom",
            "custom/t.py",
            "packages/kt-biome/creatures/swe",
            "package:kt-biome",
        ),
        ("custom", "custom/t.py", "mine", "custom:ann"),
        ("custom", "{root}/mine/t.py", None, "custom:ann"),
        ("custom", "t.py", None, "custom:ann"),
        ("custom", None, None, "custom:ann"),
        ("custom", "@/tools/t.py", None, "custom:ann"),
    ],
)
def test_where_a_tool_of_a_config_comes_from(
    tmp_path, monkeypatch, kind, module, folder, label
):
    packages = tmp_path / "packages"
    (packages / "kt-biome" / "kt_biome").mkdir(parents=True)
    monkeypatch.setattr(loc_mod, "PACKAGES_DIR", packages)
    if folder is not None:
        folder = tmp_path / folder
        folder.mkdir(parents=True)
    module = module and module.replace("{root}", str(tmp_path))
    item = ToolConfigItem(name="t", type=kind, module=module, class_name="T")
    config = AgentConfig(name="ann", agent_path=folder)
    assert config_tool_origin(item, config).label == label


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
            (dict(name="bash", options={"request_replay": "maybe"}), "request_replay"),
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
