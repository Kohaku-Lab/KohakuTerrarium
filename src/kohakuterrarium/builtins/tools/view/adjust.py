"""List the views the requesting window shows, or propose one change to one of them.

The ``ui.view`` plugin contributes this tool; it is visible only while an
attached client renders ``kt.view``. The window that sent a message in the
running turn answers; the user applies a proposal there.
"""

import asyncio
import json
import math
from typing import Any, ClassVar

from kohakuterrarium.builtins.tools.registry import register_builtin
from kohakuterrarium.builtins.tools.view.replies import (
    EXPIRED,
    NO_ANSWER,
    UNAVAILABLE,
    describe_result,
    describe_views,
)
from kohakuterrarium.errors import RendererUnavailable
from kohakuterrarium.modules.tool.base import (
    BaseTool,
    ExecutionMode,
    ToolConfig,
    ToolContext,
    ToolResult,
)
from kohakuterrarium.utils.logging import get_logger

RENDERER = "kt.view"
LIST_WAIT_S = 5.0
DEFAULT_TIMEOUT_S = 120.0
MIN_TIMEOUT_S = 5.0
MAX_TIMEOUT_S = 600.0
PROPOSAL_FALLBACK = "Proposed a view change (apply it in the web UI)"

logger = get_logger(__name__)
_closing: set[asyncio.Task] = set()


def clamp_timeout(value: Any) -> float:
    """Seconds a proposal waits: ``None`` is the default, numbers are clamped to 5-600.

    Raises ``ValueError`` for anything that is not a finite number.
    """
    if value is None:
        return DEFAULT_TIMEOUT_S
    if isinstance(value, bool):
        raise ValueError("timeout_s must be a number of seconds")
    try:
        seconds = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError("timeout_s must be a number of seconds") from exc
    if not math.isfinite(seconds):
        raise ValueError("timeout_s must be a finite number of seconds")
    return min(MAX_TIMEOUT_S, max(MIN_TIMEOUT_S, seconds))


def _revision(value: Any) -> int:
    if isinstance(value, bool):
        raise ValueError("revision must be the integer from a listing")
    if isinstance(value, int):
        return value
    if isinstance(value, float) and value.is_integer():
        return int(value)
    if isinstance(value, str) and value.strip().lstrip("-").isdigit():
        return int(value.strip())
    raise ValueError("revision must be the integer from a listing")


def _action_args(value: Any) -> dict[str, Any]:
    if value is None:
        return {}
    if isinstance(value, str):
        try:
            value = json.loads(value) if value.strip() else {}
        except json.JSONDecodeError as exc:
            raise ValueError("args must be a JSON object") from exc
    if not isinstance(value, dict):
        raise ValueError("args must be an object")
    return value


def _proposal(args: dict[str, Any]) -> dict[str, Any] | None:
    """The proposal fields, ``None`` for a listing; ``ValueError`` when incomplete."""
    view = args.get("view")
    if view is None:
        return None
    if not isinstance(view, str) or not view.strip():
        raise ValueError("view must be a view id from a listing")
    action = args.get("action")
    if not isinstance(action, str) or not action.strip() or "revision" not in args:
        raise ValueError("a proposal needs 'action' and 'revision' with 'view'")
    return {
        "view": view,
        "action": action,
        "args": _action_args(args.get("args")),
        "revision": _revision(args.get("revision")),
    }


def _turn_inputs(agent: Any) -> list[str]:
    ids = getattr(agent, "turn_input_ids", None)
    if not isinstance(ids, (tuple, list)):
        return []
    return [i for i in ids if isinstance(i, str) and i]


def _close_done(task: asyncio.Task) -> None:
    """Release a finished close task and log the error it raised."""
    _closing.discard(task)
    if task.cancelled():
        return
    error = task.exception()
    if error is not None:
        logger.warning("kt.view widget close failed", error=str(error), exc_info=error)


async def _close(handle: Any) -> None:
    """Close the widget even if this task is cancelled again while closing.

    The close task is held in ``_closing`` until it ends; its error is logged,
    never raised over the tool's result or a cancellation.
    """
    task = asyncio.ensure_future(handle.close())
    _closing.add(task)
    task.add_done_callback(_close_done)
    try:
        await asyncio.shield(task)
    except asyncio.CancelledError:
        raise
    except Exception:
        return


@register_builtin("adjust_view")
class AdjustViewTool(BaseTool):
    """Ask the requesting window for its views, or propose a change for the user to apply."""

    needs_context: bool = True
    requires_renderers: ClassVar[frozenset[str]] = frozenset({RENDERER})
    list_wait_s: float = LIST_WAIT_S

    def __init__(self, config: ToolConfig | None = None, *, timeout_s: Any = None):
        super().__init__(config)
        if timeout_s is None:
            timeout_s = self.config.extra.get("timeout_s")
        self.timeout_s = clamp_timeout(timeout_s)

    @property
    def tool_name(self) -> str:
        return "adjust_view"

    @property
    def description(self) -> str:
        return (
            "List the views in the user's window or propose a change for the user "
            "to apply. Use it when the user asks to filter or adjust what their "
            "window shows."
        )

    @property
    def execution_mode(self) -> ExecutionMode:
        return ExecutionMode.DIRECT

    def prompt_contribution(self) -> str | None:
        return (
            "The user applies a proposal in their window: report the outcome "
            "this tool returns; `applied` is the one outcome in which the view "
            "changed."
        )

    async def _execute(
        self, args: dict[str, Any], context: ToolContext | None = None
    ) -> ToolResult:
        try:
            proposal = _proposal(args or {})
        except ValueError as e:
            return ToolResult(error=str(e))
        agent = getattr(context, "agent", None) if context else None
        inputs = _turn_inputs(agent)
        widgets = getattr(context, "widgets", None) if context else None
        if not inputs or widgets is None:
            return ToolResult(output=UNAVAILABLE, exit_code=0)
        if proposal is None:
            spec = {"op": "list", "inputs": inputs}
            reply, wait_s, fallback = "views", self.list_wait_s, ""
        else:
            spec = {"op": "propose", "inputs": inputs, **proposal}
            reply, wait_s, fallback = "result", self.timeout_s, PROPOSAL_FALLBACK
        try:
            handle = await widgets.open(
                RENDERER,
                spec,
                title="View change" if proposal else "Views",
                surface="chat",
                fallback=fallback,
                routing="drop",
            )
        except RendererUnavailable:
            return ToolResult(output=UNAVAILABLE, exit_code=0)
        try:
            msg = await handle.wait({reply}, timeout_s=wait_s)
        finally:
            await _close(handle)
        if msg is None:
            return ToolResult(output=EXPIRED if proposal else NO_ANSWER, exit_code=0)
        describe = describe_result if proposal else describe_views
        return ToolResult(output=describe(msg.data), exit_code=0)
