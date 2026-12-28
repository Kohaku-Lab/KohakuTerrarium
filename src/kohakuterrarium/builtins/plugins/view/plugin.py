"""``ui.view``: let the creature change what the window shows in which the user wrote.

The plugin contributes one :class:`AdjustViewTool`, hidden until an attached
client renders ``kt.view``.
"""

from typing import Any

from kohakuterrarium.builtins.tools.view.adjust import AdjustViewTool
from kohakuterrarium.modules.plugin.base import BasePlugin
from kohakuterrarium.modules.tool.base import BaseTool


class ViewPlugin(BasePlugin):
    """Contributes ``adjust_view``."""

    name = "ui.view"
    listed = False
    description = "The creature shows you a tab, a panel or only errors when you ask."
    priority = 50

    def __init__(self, *, options: dict[str, Any] | None = None, **given: Any) -> None:
        super().__init__()
        self.tool = AdjustViewTool()
        self.set_options({**given, **(options or {})})

    @classmethod
    def current_options(cls, values: dict[str, Any]) -> dict[str, Any]:
        """``values`` without the time a proposal once waited for the user."""
        return {name: value for name, value in values.items() if name != "timeout_s"}

    def contribute_tools(self) -> list[BaseTool]:
        return [self.tool]
