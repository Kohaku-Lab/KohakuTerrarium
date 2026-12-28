"""Agent side of the tool gate: follow what is visible, and refuse what is not.

``watch_renderers`` subscribes to the output router; a renderer change that
alters the visible tool set, or a renderer that prompt text depends on
(``BasePlugin.prompt_renderers``, ``BaseTool.guidance_renderers``), composes the
system prompt again at once when idle, or at the next LLM request while a turn is
running. Tools a plugin shows or hides for another reason, such as a changed
setting, count at the next request. A call to a tool that is off or hidden does not
run, whatever tool list the model was sent.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

from kohakuterrarium.core.tools.gate import (
    is_subagent_visible,
    is_tool_visible,
    tool_turned_off_message,
    tool_unavailable_message,
    visible_catalog,
    visible_subagent_names,
    visible_tool_names,
)
from kohakuterrarium.modules.plugin.base import ToolVisibility


@contextmanager
def one_prompt_refresh(agent: Any) -> Iterator[None]:
    """Rebuild ``agent``'s system prompt once for every change made in the block.

    The rebuild happens when the outermost block ends, or at a model request
    before that. A host without prompt refreshing runs the block as it is.
    """
    apply = getattr(agent, "apply_pending_prompt_refresh", None)
    if not callable(apply):
        yield
        return
    agent._prompt_refresh_holds += 1
    try:
        yield
    finally:
        agent._prompt_refresh_holds -= 1
        if not agent._prompt_refresh_holds:
            apply()


def prompt_is_stale(agent: Any) -> None:
    """Have ``agent``'s system prompt rebuilt before its next model request."""
    if callable(getattr(agent, "apply_pending_prompt_refresh", None)):
        agent._prompt_refresh_pending = True
        agent._prompt_tool_key = None


class AgentToolGateMixin:
    """Renderer-driven prompt refresh for ``Agent``."""

    registry: Any
    # Open ``one_prompt_refresh`` blocks.
    _prompt_refresh_holds: int = 0

    def _visible_catalog(self, *, aside: bool = False) -> ToolVisibility | None:
        """The model-visible tool catalog for the current plugins and renderers.

        With ``aside`` also what its context has no room to describe.
        """
        return visible_catalog(
            self.registry,
            getattr(self, "plugins", None),
            getattr(self, "output_router", None),
            aside=aside,
        )

    def offers_tool(self, name: str) -> bool:
        """Whether the model may see and call the tool ``name`` now."""
        return self.registry.get_tool(name) is not None and is_tool_visible(
            name, self._visible_catalog()
        )

    def _call_refusal(self, name: str) -> str | None:
        """Why the model may not call the tool or sub-agent ``name`` now; None if it may."""
        name = self.registry.current_name(name)
        visibility = self._visible_catalog(aside=True)
        if name in self.registry.list_subagents():
            if not self.registry.is_tool_enabled(name):
                return tool_turned_off_message(name, "Sub-agent")
            allowed = is_subagent_visible(name, visibility)
        elif self.registry.get_tool(name) is not None:
            if not self.registry.is_tool_enabled(name):
                return tool_turned_off_message(name)
            allowed = is_tool_visible(name, visibility)
        else:
            allowed = not self.was_offered(name)
        return None if allowed else tool_unavailable_message(name)

    def _visible_tool_key(
        self,
    ) -> tuple[frozenset[str], frozenset[str], frozenset[str]]:
        """Visible tools, sub-agents and prompt-relevant renderers: what the prompt shows."""
        visibility = self._visible_catalog()
        tools = frozenset(visible_tool_names(self.registry, visibility))
        return (
            tools,
            frozenset(visible_subagent_names(self.registry, visibility)),
            self._prompt_renderer_key(tools),
        )

    def _prompt_renderer_key(self, visible: frozenset[str]) -> frozenset[str]:
        """Attached renderers a visible tool's or active plugin's prompt text depends on."""
        plugins = getattr(self, "plugins", None)
        wanted = plugins.prompt_renderers() if plugins is not None else frozenset()
        for name in visible:
            tool = self.registry.get_tool(name)
            wanted = wanted | getattr(tool, "guidance_renderers", frozenset())
        if not wanted:
            return frozenset()
        router = getattr(self, "output_router", None)
        renderers = getattr(router, "ui_renderers", None)
        present = renderers() if callable(renderers) else {}
        return frozenset(r for r in present if r in wanted)

    def watch_renderers(self) -> None:
        """Subscribe to renderer changes on the output router, when it reports them."""
        self._prompt_tool_key = self._visible_tool_key()
        router = getattr(self, "output_router", None)
        subscribe = getattr(router, "add_renderers_listener", None)
        if callable(subscribe):
            subscribe(self._on_renderers_changed)

    def _on_renderers_changed(self, old: dict, new: dict) -> None:
        """Mark the prompt stale when the visible catalog changed; apply it if idle."""
        if self._visible_tool_key() == getattr(self, "_prompt_tool_key", None):
            self._prompt_refresh_pending = False
            return
        self._prompt_refresh_pending = True
        if not getattr(self, "is_processing", False):
            self.apply_pending_prompt_refresh()

    def follow_visible_tools(self) -> bool:
        """Rebuild the system prompt if it was built for other tools than are visible."""
        built_for = getattr(self, "_prompt_tool_key", None)
        if built_for is not None and built_for != self._visible_tool_key():
            self._prompt_refresh_pending = True
        return self.apply_pending_prompt_refresh()

    def apply_pending_prompt_refresh(self) -> bool:
        """Rebuild the system prompt if a change left it stale."""
        if not getattr(self, "_prompt_refresh_pending", False):
            return False
        self._prompt_refresh_pending = False
        self._rebuild_system_prompt()
        return True
