"""Unit tests for the ``ui.apps`` builtin plugin."""

import re
from pathlib import Path
from types import SimpleNamespace

import pytest

from kohakuterrarium.builtins.plugin_catalog import lookup_plugin
from kohakuterrarium.builtins.plugins.apps.plugin import (
    FULL_PAGE_PART,
    WITH_INLINE_LINE,
    AppsPlugin,
)
from kohakuterrarium.builtins.tools.canvas.tool import CanvasTool
from kohakuterrarium.core.registry import Registry
from kohakuterrarium.modules.plugin.base import PluginContext, ToolVisibility
from kohakuterrarium.modules.tool.base import ToolResult
from tests.unit.test_tool_doc_shape import DISCOURAGING


def test_catalog_resolves_ui_apps():
    spec = lookup_plugin("ui.apps")
    assert spec == {
        "module": "kohakuterrarium.builtins.plugins.apps.plugin",
        "class": "AppsPlugin",
    }


def test_contributes_one_configured_canvas_tool():
    plugin = AppsPlugin(allowed_hosts=["tailwind"], default_surface="chat")
    (tool,) = plugin.contribute_tools()
    assert isinstance(tool, CanvasTool) and tool is plugin.contribute_tools()[0]
    assert tool.allowed_hosts == ("cdn.tailwindcss.com",)
    assert tool.default_surface == "chat"
    assert plugin.get_options() == {
        "allowed_hosts": ["tailwind"],
        "default_surface": "chat",
        "max_document_kb": 256,
    }


def test_options_changed_in_a_session_reach_the_tool_together_or_not_at_all():
    plugin = AppsPlugin()
    plugin.set_options({"allowed_hosts": ["cdn.example.org"], "max_document_kb": 64})
    assert plugin.tool.allowed_hosts == ("cdn.example.org",)
    assert plugin.tool.max_document_bytes == 64 * 1024
    before = plugin.get_options()
    with pytest.raises(ValueError):
        plugin.set_options({"max_document_kb": 8, "allowed_hosts": ["http://a.b"]})
    assert plugin.get_options() == before
    assert plugin.tool.max_document_bytes == 64 * 1024


def test_options_dict_and_defaults():
    plugin = AppsPlugin(options={"allowed_hosts": [], "max_document_kb": 64})
    assert plugin.tool.allowed_hosts == ()
    assert plugin.tool.max_document_bytes == 64 * 1024
    assert "esm.sh" in AppsPlugin().tool.allowed_hosts


def test_bad_hosts_fail_the_load():
    with pytest.raises(ValueError):
        AppsPlugin(allowed_hosts=["http://evil.example"])


def _context(renderers, visible, tool=None):
    registry = Registry()
    if visible:
        registry.register_tool(tool or CanvasTool(always_offered=False))
    router = SimpleNamespace(ui_renderers=lambda: dict(renderers))
    agent = SimpleNamespace(
        output_router=router,
        registry=registry,
        _visible_catalog=lambda: ToolVisibility(
            allowed_tools=frozenset({"canvas"} if visible else set())
        ),
    )
    return PluginContext(_host_agent=agent)


def test_presentation_part_follows_canvas_visibility():
    plugin = AppsPlugin()
    assert plugin.presentation_contribution(_context({}, visible=False)) is None
    assert plugin.presentation_contribution(PluginContext()) is None
    part = plugin.presentation_contribution(_context({"kt.app": 1}, visible=True))
    assert part == FULL_PAGE_PART
    assert "prefer it to long Markdown" in part
    with_inline = plugin.presentation_contribution(
        _context({"kt.app": 1, "kt.ui": 1}, visible=True)
    )
    assert with_inline == f"{FULL_PAGE_PART} {WITH_INLINE_LINE}"
    assert plugin.prompt_renderers == frozenset({"kt.ui", "kt.app"})
    for phrase in DISCOURAGING:
        assert phrase not in with_inline.lower()


def test_the_part_needs_a_client_that_draws_pages():
    terminal = _context({"kt.ui": 1}, visible=True, tool=CanvasTool())
    assert AppsPlugin().presentation_contribution(terminal) is None


@pytest.mark.parametrize(
    ("tool", "path", "draws", "success", "told"),
    [
        ("write", "logo.svg", True, True, True),
        ("edit", "a/LOGO.SVG", True, True, True),
        ("write", "logo.svg", False, True, False),
        ("write", "logo.svg", True, False, False),
        ("write", "page.html", True, True, False),
        ("read", "logo.svg", True, True, False),
    ],
)
async def test_a_drawing_in_a_file_says_how_to_show_it(
    tool, path, draws, success, told
):
    plugin = AppsPlugin()
    renderers = {"kt.app": 1} if draws else {"kt.ui": 1}
    await plugin.on_load(_context(renderers, visible=True, tool=CanvasTool()))
    given = ToolResult(output="Created", error=None if success else "no")
    result = await plugin.post_tool_execute(given, tool_name=tool, args={"path": path})
    text = "Created" if result is None else result.output
    assert ("`canvas`" in text) is told and text.startswith("Created")


GEMS_CSS = (
    Path(__file__).parents[4]
    / "src/kohakuterrarium-frontend/src/features/chat/widgets/app/page/gems"
    / "kohaku-gems.css"
)


def test_the_topic_of_the_look_names_only_what_the_style_sheet_has():
    plugin = AppsPlugin()
    assert plugin.doc_topics(None) == ["gems"]
    assert plugin.doc_topic("nope", None) is None
    doc, css = plugin.doc_topic("gems", None), GEMS_CSS.read_text(encoding="utf-8")
    classes = {
        name
        for names in re.findall(r'class="([^"]+)"', doc)
        for name in names.split()
        if name.startswith("kg-")
    }
    classes |= set(re.findall(r"`(kg-[a-z-]+[a-z])`", doc))
    icons = re.search(r"`kg-i-` and (.*?)\.\n", doc, re.S)[1]
    classes |= {f"kg-i-{name}" for name in re.split(r",\s+", icons)}
    assert len(classes) > 60
    missing = [name for name in classes if not re.search(rf"\.{name}(?![\w-])", css)]
    assert missing == []
    tokens = set(re.findall(r"--kg-(?!min\b)[a-z0-9-]*[a-z0-9](?![-…a-z])", doc))
    assert [name for name in tokens if f"{name}:" not in css] == []
