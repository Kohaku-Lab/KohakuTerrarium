"""``ui.apps``: the ``canvas`` tool for whoever talks to a client that draws pages.

The plugin contributes one :class:`CanvasTool` configured from its options, and
the full-page part of ``## Presenting your answer``. Both stay hidden until an
attached client renders ``kt.app``.
"""

from dataclasses import replace
from typing import Any

from kohakuterrarium.builtins.plugins.apps.gems import GEMS_DOC, GEMS_TOPIC
from kohakuterrarium.builtins.tools.canvas.call import SURFACES
from kohakuterrarium.builtins.tools.canvas.hosts import DEFAULT_HOSTS, PRESETS
from kohakuterrarium.builtins.tools.canvas.page import RENDERER
from kohakuterrarium.builtins.tools.canvas.tool import CanvasTool
from kohakuterrarium.core.tools.gate import router_renderers, visible_tool_names
from kohakuterrarium.modules.plugin.base import BasePlugin, PluginContext
from kohakuterrarium.modules.plugin.option_validation import (
    PluginOptionError,
    validate_plugin_options,
)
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

    @classmethod
    def option_schema(cls) -> dict[str, dict[str, Any]]:
        return {
            "allowed_hosts": {
                "type": "list",
                "item_type": "string",
                "default": [DEFAULT_HOSTS],
                "doc": (
                    "Where pages may load scripts, styles and fonts from: host names, "
                    f"or the groups {', '.join(PRESETS)}. Empty = from nowhere."
                ),
            },
            "default_surface": {
                "type": "enum",
                "values": list(SURFACES),
                "default": SURFACES[0],
                "doc": "Where a new page opens: beside the chat, or in it.",
            },
            "max_document_kb": {
                "type": "int",
                "min": 1,
                "default": 256,
                "doc": "The largest page or document, in KB.",
            },
        }

    def __init__(self, *, options: dict[str, Any] | None = None, **given: Any) -> None:
        super().__init__()
        self._context: PluginContext | None = None
        self.tool = CanvasTool(always_offered=False)
        self.set_options({**given, **(options or {})})

    def set_options(self, values: dict[str, Any]) -> dict[str, Any]:
        """Take the options that are usable together, or none of them."""
        hosts = values.get("allowed_hosts")
        if isinstance(hosts, str):
            values = {**values, "allowed_hosts": [hosts]}
        schema = self.option_schema()
        cleaned = validate_plugin_options(self.name, values, schema)
        defaults = {name: spec["default"] for name, spec in schema.items()}
        chosen = {**defaults, **self.options, **cleaned}
        chosen = {k: defaults[k] if v is None else v for k, v in chosen.items()}
        try:
            self.tool.configure(
                {k: v for k, v in chosen.items() if v != defaults[k]}
            )
        except ValueError as exc:
            raise PluginOptionError(str(exc)) from exc
        self.options = chosen
        return self.get_options()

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
