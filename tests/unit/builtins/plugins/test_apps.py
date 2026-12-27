"""Unit tests for the ``ui.apps`` builtin plugin."""

import re
from pathlib import Path
from types import SimpleNamespace

import pytest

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


def test_options_reach_the_tool_together_or_not_at_all():
    plugin = AppsPlugin(allowed_hosts=["tailwind"], default_surface="chat")
    (tool,) = plugin.contribute_tools()
    assert tool.allowed_hosts == ("cdn.tailwindcss.com",)
    assert tool.default_surface == "chat"
    plugin.set_options({"allowed_hosts": ["cdn.example.org"], "max_document_kb": 64})
    before = plugin.get_options()
    with pytest.raises(ValueError):
        plugin.set_options({"max_document_kb": 8, "allowed_hosts": ["http://a.b"]})
    assert plugin.get_options() == before
    assert tool.allowed_hosts == ("cdn.example.org",)
    assert tool.max_document_bytes == 64 * 1024
    with pytest.raises(ValueError):
        AppsPlugin(allowed_hosts=["http://evil.example"])
    assert AppsPlugin(options={"allowed_hosts": []}).tool.allowed_hosts == ()
    assert "esm.sh" in AppsPlugin().tool.allowed_hosts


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


@pytest.mark.parametrize(
    ("renderers", "visible"), [({"kt.app": 1}, False), ({"kt.ui": 1}, True)]
)
def test_no_page_is_taught_without_the_tool_or_a_client_that_draws_it(
    renderers, visible
):
    context = _context(renderers, visible, tool=CanvasTool())
    assert AppsPlugin().presentation_contribution(context) is None


def test_the_part_does_not_discourage():
    part = f"{FULL_PAGE_PART} {WITH_INLINE_LINE}".lower()
    assert not [phrase for phrase in DISCOURAGING if phrase in part]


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
    / "src"
    / "kohakuterrarium-frontend"
    / "src"
    / "features"
    / "pageFrame"
    / "page"
    / "gems"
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
