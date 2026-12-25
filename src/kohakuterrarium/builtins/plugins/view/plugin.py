"""``ui.view``: let the agent propose changes to the views of the window that asked.

The plugin contributes one :class:`AdjustViewTool`, hidden until an attached
client renders ``kt.view``. It is off by default.
"""

from typing import Any

from kohakuterrarium.modules.plugin.base import BasePlugin
from kohakuterrarium.modules.plugin.option_validation import (
    PluginOptionError,
    validate_plugin_options,
)
from kohakuterrarium.modules.tool.base import BaseTool
from kohakuterrarium.builtins.tools.view.adjust import (
    DEFAULT_TIMEOUT_S,
    MAX_TIMEOUT_S,
    MIN_TIMEOUT_S,
    AdjustViewTool,
    clamp_timeout,
)


class ViewPlugin(BasePlugin):
    """Contributes ``adjust_view`` with the configured proposal timeout."""

    name = "ui.view"
    listed = False
    description = "View proposals: the agent proposes view changes the user applies."
    priority = 50

    @classmethod
    def option_schema(cls) -> dict[str, dict[str, Any]]:
        return {
            "timeout_s": {
                "type": "float",
                "default": DEFAULT_TIMEOUT_S,
                "doc": (
                    "Seconds a proposal waits for the user to apply or cancel it, "
                    f"clamped to {MIN_TIMEOUT_S:g}-{MAX_TIMEOUT_S:g}."
                ),
            },
        }

    def __init__(
        self, *, timeout_s: Any = None, options: dict[str, Any] | None = None
    ) -> None:
        super().__init__()
        opts: dict[str, Any] = dict(options or {})
        if timeout_s is not None:
            opts.setdefault("timeout_s", timeout_s)
        cleaned = validate_plugin_options(self.name, opts, self.option_schema())
        self.options = {"timeout_s": cleaned.get("timeout_s")}
        self.tool = AdjustViewTool()
        self.refresh_options()

    def refresh_options(self) -> None:
        """Clamp the timeout and hand it to the tool."""
        try:
            seconds = clamp_timeout(self.options.get("timeout_s"))
        except ValueError as exc:
            raise PluginOptionError(str(exc)) from exc
        self.options["timeout_s"] = seconds
        self.tool.timeout_s = seconds

    def contribute_tools(self) -> list[BaseTool]:
        return [self.tool]
