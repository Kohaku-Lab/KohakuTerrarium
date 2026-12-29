"""Change what the window shows in which the user wrote, or say what it shows now.

The ``ui.view`` plugin contributes this tool; it is visible only while an
attached client renders ``kt.view``.
"""

from typing import Any, ClassVar

from kohakuterrarium.errors import RendererUnavailable
from kohakuterrarium.builtins.tools.registry import register_builtin
from kohakuterrarium.builtins.tools.view.replies import (
    GONE,
    NO_MESSAGE,
    answer_said,
    from_elsewhere,
    which_window,
)
from kohakuterrarium.core.incoming.viewing import ADJUST_VIEW, window_of
from kohakuterrarium.core.incoming.ways import way_said
from kohakuterrarium.modules.tool.base import (
    BaseTool,
    ExecutionMode,
    ToolConfig,
    ToolContext,
    ToolResult,
)

RENDERER = "kt.view"
VERSION = 2
WAIT_S = 6.0


def _word(value: Any) -> str:
    """A name or value as the page writes it; ``on`` and ``off`` may come as booleans."""
    if isinstance(value, bool):
        return "on" if value else "off"
    return str(value if value is not None else "").strip()


def _window(agent: Any, chosen: Any) -> tuple[dict[str, Any] | None, str]:
    """The window the running turn was asked from, or why there is none."""
    inputs = tuple(getattr(agent, "turn_inputs", None) or ())
    if not inputs:
        return None, NO_MESSAGE
    windows: dict[str, tuple[dict[str, Any], str]] = {}
    for event in inputs:
        if (window := window_of(event)) is not None:
            windows[window["page"]] = (window, event.get_text_content())
    if not windows:
        return None, from_elsewhere(way_said(inputs[-1]))
    found = list(windows.values())
    if len(found) == 1:
        return found[0][0], ""
    number = _word(chosen)
    if number.isdigit() and 1 <= int(number) <= len(found):
        return found[int(number) - 1][0], ""
    return None, which_window([text for _, text in found])


@register_builtin("adjust_view")
class AdjustViewTool(BaseTool):
    """Show the user something in the window they wrote in, at once."""

    works = "here"
    changes_nothing = True
    needs_context: bool = True
    requires_renderers: ClassVar[frozenset[str]] = frozenset({RENDERER})

    def __init__(self, config: ToolConfig | None = None, *, wait_s: float = WAIT_S):
        super().__init__(config)
        self.wait_s = wait_s

    @property
    def tool_name(self) -> str:
        return ADJUST_VIEW

    @property
    def description(self) -> str:
        return (
            "Change what the user's KT page shows: a tab, the graph beside the chat, "
            "only errors. Use it when they ask to see something there."
        )

    @property
    def execution_mode(self) -> ExecutionMode:
        return ExecutionMode.DIRECT

    async def _execute(
        self, args: dict[str, Any], context: ToolContext | None = None
    ) -> ToolResult:
        change, to = _word(args.get("change")), _word(args.get("to"))
        if bool(change) != bool(to):
            return ToolResult(
                error="Give `change` and `to` together, or neither to read what is shown"
            )
        agent = getattr(context, "agent", None)
        widgets = getattr(context, "widgets", None)
        window, why = _window(agent, args.get("window"))
        if window is None:
            return ToolResult(output=why, exit_code=0)
        if widgets is None:
            return ToolResult(output=GONE, exit_code=0)
        spec = {"page": window["page"], "message": window["message"], "op": "look"}
        if change:
            spec |= {"op": "set", "change": change, "to": to}
        try:
            answer = await widgets.ask(
                RENDERER,
                spec,
                names={"view"},
                timeout_s=self.wait_s,
                of_person=False,
                surface="chat",
                routing="drop",
                version=VERSION,
            )
        except RendererUnavailable:
            answer = None
        said = GONE if answer is None else answer_said(answer.data, change, to)
        return ToolResult(output=said, exit_code=0)
