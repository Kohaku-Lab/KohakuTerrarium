"""Per-agent switch: turn any registered tool or sub-agent off or on.

A turned-off one leaves the model-visible catalog (``core/tools/gate.py``),
is refused by the executor when called anyway, and is saved with the session.
"""

from typing import Any

from kohakuterrarium.core.agent.history.selection import persist_tool_selection
from kohakuterrarium.errors import NotFoundError
from kohakuterrarium.core.tools.switch import (
    framework_tool_warning as framework_tool_warning,
)
from kohakuterrarium.core.tools.switch import switch_tool as switch_tool
from kohakuterrarium.core.tools.switch import tool_switch_state as tool_switch_state
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.tool_names import PARTS, current_tool_names

logger = get_logger(__name__)


class AgentToolEnablementMixin:
    """``set_tool_enabled`` / ``is_tool_enabled`` / ``disabled_tools`` for ``Agent``.

    Applies to this agent's own catalog only: sub-agents build their own
    registry from their config and keep every tool they list.
    """

    registry: Any

    @property
    def disabled_tools(self) -> frozenset[str]:
        """Names of the tools and sub-agents turned off for this agent."""
        return self.registry.disabled_tools

    def is_tool_enabled(self, name: str) -> bool:
        """Whether ``name`` is on for this agent."""
        return self.registry.is_tool_enabled(name)

    def set_tool_enabled(self, name: str, enabled: bool) -> bool:
        """Turn a tool or sub-agent on or off; return whether its state changed.

        Raises :class:`NotFoundError` for a name that is not registered (a
        turned-off name that is no longer registered can still be turned on).
        The change is saved to the session and the system prompt is rebuilt.
        """
        registry = self.registry
        there = registry.get_tool(name) or registry.get_subagent(name)
        if there is None and registry.is_tool_enabled(name):
            raise NotFoundError(f"Unknown tool: {name!r}")
        changed = registry.set_tool_enabled(name, bool(enabled))
        if not changed:
            return False
        persist_tool_selection(self, sorted(registry.disabled_tools))
        self._refresh_prompt_for_tools()
        logger.info("Tool switched", tool_name=name, enabled=bool(enabled))
        return True

    def restore_disabled_tools(self, names: list[str]) -> None:
        """Replace the turned-off set with saved names, registered or not."""
        registry = self.registry
        wanted = set(current_tool_names(n for n in names if n not in PARTS))
        for name in registry.disabled_tools - wanted:
            registry.set_tool_enabled(name, True)
        for name in wanted:
            registry.set_tool_enabled(name, False)
        self._refresh_prompt_for_tools()

    def _refresh_prompt_for_tools(self) -> None:
        if getattr(self, "_controller_config", None) is None:
            return
        self.refresh_system_prompt()
