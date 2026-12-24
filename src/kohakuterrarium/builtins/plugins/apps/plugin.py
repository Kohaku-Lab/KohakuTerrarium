"""``ui.apps``: the ``canvas`` tool for whoever talks to a client that draws pages.

The plugin contributes one :class:`CanvasTool` configured from its options, and
the full-page part of ``## Presenting your answer``. Both stay hidden until an
attached client renders ``kt.app``.
"""

from dataclasses import replace
from typing import Any

from kohakuterrarium.builtins.plugins.apps.gems import GEMS_DOC, GEMS_TOPIC
from kohakuterrarium.builtins.tools.canvas.page import RENDERER
from kohakuterrarium.builtins.tools.canvas.tool import CanvasTool
from kohakuterrarium.core.tools.gate import router_renderers, visible_tool_names
from kohakuterrarium.modules.plugin.base import BasePlugin, PluginContext
from kohakuterrarium.modules.tool.base import BaseTool, ToolResult

FULL_PAGE_PART = (
    "### Full-page apps\n\n"
    "When the user asks for a page, dashboard, simulation, game, or anything "
    "interactive or visual at full size, build it with `canvas`; prefer it to "
    "long Markdown. Text or code to keep goes there as `doc` or `code`, and a logo, "
    "icon or drawing as an SVG `image`: the user sees it, you too, and each change "
    "is a version."
)
WITH_INLINE_LINE = (
    "When inline UI is not enough, use `canvas`: a full page, an app you "
    "will change later, or results the user sends back. A small custom visual "
    "stays inline as `html`."
)

# The tools whose result may be a drawing that only a file shows.
FILE_TOOLS = frozenset({"write", "edit", "multi_edit"})
LOOK_NOTE = (
    "The user does not see this drawing in the chat. If it is for them to look at, "
    "show it with `canvas` (make, kind `image`, this path): you see it drawn as "
    "well, and after a change the same call makes the next version."
)


class AppsPlugin(BasePlugin):
    """Contributes ``canvas`` with the configured host allow-list and limits."""

    name = "ui.apps"
    description = "Canvas: pages, documents, code and images beside the chat."
    priority = 50
    prompt_renderers = frozenset({"kt.ui", RENDERER})
    doc_prefix = "canvas"

    def __init__(
        self,
        *,
        allowed_hosts: Any = None,
        default_surface: str = "canvas",
        max_document_kb: int = 256,
        options: dict[str, Any] | None = None,
    ) -> None:
        super().__init__()
        self._context: PluginContext | None = None
        opts = dict(options or {})
        opts.setdefault("allowed_hosts", allowed_hosts)
        opts.setdefault("default_surface", default_surface)
        opts.setdefault("max_document_kb", max_document_kb)
        self.tool = CanvasTool(
            always_offered=False,
            allowed_hosts=opts["allowed_hosts"],
            default_surface=opts["default_surface"],
            max_document_kb=opts["max_document_kb"],
        )
        self.options = {
            "allowed_hosts": list(self.tool.allowed_hosts),
            "default_surface": self.tool.default_surface,
            "max_document_kb": self.tool.max_document_bytes // 1024,
        }

    async def on_load(self, context: PluginContext) -> None:
        self._context = context

    def contribute_tools(self) -> list[BaseTool]:
        return [self.tool]

    def doc_topics(self, context: PluginContext | None) -> list[str]:
        return [GEMS_TOPIC]

    def doc_topic(self, topic: str, context: PluginContext | None) -> str | None:
        return GEMS_DOC if topic == GEMS_TOPIC else None

    def presentation_contribution(self, context: PluginContext) -> str | None:
        renderers = _shown_by(context)
        if RENDERER not in renderers:
            return None
        if "kt.ui" in renderers:
            return f"{FULL_PAGE_PART} {WITH_INLINE_LINE}"
        return FULL_PAGE_PART

    async def post_tool_execute(self, result: Any, **kwargs: Any) -> Any | None:
        """Say how a drawing written into a file comes before the user."""
        path = str((kwargs.get("args") or {}).get("path") or "")
        if not path.lower().endswith(".svg") or not isinstance(result, ToolResult):
            return None
        if kwargs.get("tool_name") not in FILE_TOOLS or not result.success:
            return None
        if not isinstance(result.output, str) or RENDERER not in _shown_by(
            self._context
        ):
            return None
        return replace(result, output=f"{result.output}\n{LOOK_NOTE}")


def _shown_by(context: PluginContext | None) -> frozenset[str]:
    """What the attached client draws, nothing while the creature has no ``canvas``."""
    agent = getattr(context, "host_agent", None)
    catalog = getattr(agent, "_visible_catalog", None)
    registry = getattr(agent, "registry", None)
    if not callable(catalog) or registry is None:
        return frozenset()
    if "canvas" not in visible_tool_names(registry, catalog()):
        return frozenset()
    return frozenset(router_renderers(getattr(agent, "output_router", None)))
