"""Track runtime budgets and gate work after configured hard limits.

Turn, walltime, and tool-call axes are optional. The plugin owns accounting,
alarm injection, and tool or sub-agent blocking without host-level budget state.
"""

import math
import time
from typing import Any

from kohakuterrarium.core.budget import AlarmState, BudgetAxis, BudgetSet
from kohakuterrarium.core.conversation.slips import beside_newest
from kohakuterrarium.modules.plugin.base import (
    BasePlugin,
    PluginBlockError,
    PluginContext,
)
from kohakuterrarium.modules.plugin.option_validation import PluginOptionError

_UNITS = {"turn": "model calls", "walltime": "seconds", "tool_call": "tool calls"}


class BudgetPlugin(BasePlugin):
    """Self-contained multi-axis runtime budget enforcement."""

    name = "budget"
    description = "Limits turns, tool calls and time: a reminder first, then the end."
    # Budget gates run before most user plugins to prevent downstream side effects.
    priority = 5

    @classmethod
    def option_schema(cls) -> dict[str, dict[str, Any]]:
        return {
            "turn_budget": {
                "type": "dict",
                "default": None,
                "placeholder": '{"soft": 30, "hard": 50}',
                "doc": (
                    "Model calls: {soft: N, hard: M}. At soft the creature is "
                    "reminded, at hard its tools end. Without hard it is reminded "
                    "every N."
                ),
            },
            "walltime_budget": {
                "type": "dict",
                "default": None,
                "placeholder": '{"soft": 30, "hard": 50}',
                "doc": "Seconds spent in model calls: {soft: N, hard: M}.",
            },
            "tool_call_budget": {
                "type": "dict",
                "default": None,
                "placeholder": '{"soft": 30, "hard": 50}',
                "doc": "Tool calls: {soft: N, hard: M}.",
            },
        }

    def __init__(
        self,
        *,
        turn_budget: Any = None,
        walltime_budget: Any = None,
        tool_call_budget: Any = None,
        options: dict[str, Any] | None = None,
    ) -> None:
        super().__init__()
        # Support both loader-style keyword options and direct nested construction.
        opts: dict[str, Any] = dict(options or {})
        if turn_budget is not None and "turn_budget" not in opts:
            opts["turn_budget"] = turn_budget
        if walltime_budget is not None and "walltime_budget" not in opts:
            opts["walltime_budget"] = walltime_budget
        if tool_call_budget is not None and "tool_call_budget" not in opts:
            opts["tool_call_budget"] = tool_call_budget
        self.options = {
            "turn_budget": opts.get("turn_budget"),
            "walltime_budget": opts.get("walltime_budget"),
            "tool_call_budget": opts.get("tool_call_budget"),
        }
        _validate_budget_options(self.options)
        self._turn_started_at: float | None = None
        self._pending: list[tuple[str, AlarmState]] = []
        self._retained_axes: dict[str, BudgetAxis] = {}
        self.refresh_options()

    def refresh_options(self) -> None:
        """Update limits without losing already-accounted usage."""
        budgets = _build_budget_set(self.options)
        previous = getattr(self, "_budgets", None)
        retained = dict(self._retained_axes)
        changed: set[str] = set()
        alarms: list[tuple[str, AlarmState]] = []
        for name in ("turn", "walltime", "tool_call"):
            axis = getattr(budgets, name, None)
            old = getattr(previous, name, None)
            if axis is None:
                if old is not None:
                    changed.add(name)
                continue
            if old is not None and (old.soft, old.hard) == (axis.soft, axis.hard):
                setattr(budgets, name, old)
                continue
            changed.add(name)
            saved = retained.get(name)
            if saved is not None:
                axis.used = saved.used
            axis.consume(0)
            alarms.extend((name, state) for state in axis.pending_transitions)
            axis.pending_transitions.clear()
            retained[name] = axis
        self._pending = [item for item in self._pending if item[0] not in changed]
        self._pending.extend(alarms)
        self._retained_axes = retained
        self._budgets = budgets

    def set_options(self, values: dict[str, Any]) -> dict[str, Any]:
        """Reject non-finite nested limits before mutating live options."""
        candidate = {**self.get_options(), **(values or {})}
        _validate_budget_options(candidate)
        # BasePlugin logs refresh failures after mutating options. Validate
        # nested numeric values first so a failed update remains atomic.
        try:
            _build_budget_set(candidate)
        except (TypeError, ValueError) as exc:
            raise PluginOptionError("Budget limits must be numeric") from exc
        return super().set_options(values)

    @property
    def budgets(self) -> BudgetSet | None:
        """Internal :class:`BudgetSet`; ``None`` when no axis is configured."""
        return self._budgets

    def ui_state(self) -> dict[str, Any]:
        """Per-axis usage for the dashboard's budget panel."""
        budgets = self._budgets
        if budgets is None:
            return {"configured": False, "axes": {}, "hard_walled": False}
        return {
            "configured": True,
            "axes": budgets.snapshot(),
            "hard_walled": budgets.is_hard_walled(),
        }

    async def on_load(self, context: PluginContext) -> None:  # noqa: ARG002
        return None

    def get_prompt_content(self, context: PluginContext) -> str | None:  # noqa: ARG002
        budgets = self._budgets
        if budgets is None:
            return None
        axes = [
            axis
            for axis in (budgets.turn, budgets.walltime, budgets.tool_call)
            if axis is not None
        ]
        if not axes:
            return None
        lines = [
            "## Your budget",
            "",
            "Your work is counted, and a note tells you when it reaches a mark:",
            "",
            *(_axis_line(axis) for axis in axes),
        ]
        if any(axis.hard > 0 for axis in axes):
            lines += [
                "",
                "Plan to be done by the reminder. After it, take only the steps the "
                "answer needs; at the end your tools stop and you answer in text "
                "with what you have.",
            ]
        return "\n".join(lines)

    async def pre_llm_call(
        self, messages: list[dict], **kwargs: Any
    ) -> list[dict] | None:
        self._turn_started_at = time.monotonic()
        if not self._pending:
            return None
        injected = [
            {
                "role": "user",
                "content": _format_alarm(axis_name, state, self._budgets),
            }
            for axis_name, state in self._pending
        ]
        self._pending.clear()
        return beside_newest(messages, injected)

    async def post_llm_call(
        self,
        messages: list[dict],
        response: str,
        usage: dict,
        **kwargs: Any,
    ) -> None:
        if self._budgets is None:
            return None
        started = self._turn_started_at or time.monotonic()
        self._budgets.tick(turns=1, seconds=max(time.monotonic() - started, 0.0))
        self._pending.extend(self._budgets.drain_alarms())
        self.ui_emit("state", self.ui_state())
        return None

    async def pre_tool_execute(self, args: dict, **kwargs: Any) -> None:
        if self._budgets is not None and self._budgets.is_hard_walled():
            raise PluginBlockError(
                f"{_used_up(self._budgets)}\nTools are no longer available; "
                "return your final text answer."
            )
        return None

    async def post_tool_execute(self, result: Any, **kwargs: Any) -> None:
        if self._budgets is not None:
            self._budgets.tick(tool_calls=1)
            self.ui_emit("state", self.ui_state())
        return None

    async def pre_subagent_run(self, task: str, **kwargs: Any) -> str | None:
        if self._budgets is not None and self._budgets.is_hard_walled():
            raise PluginBlockError(
                f"{_used_up(self._budgets)}\nSub-agent dispatch disabled. "
                "Return your final text answer."
            )
        return task


def _used_up(budgets: BudgetSet) -> str:
    """Which budget ended the work, its number, and the option that sets it."""
    name = budgets.exhausted_axis()
    axis = getattr(budgets, name)
    return (
        f"Budget exhausted: the limit of {axis.hard:g} {_UNITS[name]} is reached "
        f"(option {name}_budget of the plugin budget)."
    )


def _build_budget_set(opts: dict[str, Any]) -> BudgetSet | None:
    turn = _axis_from_option("turn", opts.get("turn_budget"))
    walltime = _axis_from_option("walltime", opts.get("walltime_budget"))
    tool_call = _axis_from_option("tool_call", opts.get("tool_call_budget"))
    if turn is None and walltime is None and tool_call is None:
        return None
    return BudgetSet(turn=turn, walltime=walltime, tool_call=tool_call)


def _axis_from_option(name: str, value: Any) -> BudgetAxis | None:
    if value is None:
        return None
    soft: float = 0.0
    hard: float = 0.0
    if isinstance(value, dict):
        hard = float(value.get("hard", value.get("limit", 0)) or 0)
        soft = float(value.get("soft", 0) or 0)
    elif isinstance(value, (list, tuple)) and len(value) >= 2:
        soft = float(value[0])
        hard = float(value[1])
    else:
        return None
    if hard <= 0 and soft <= 0:
        return None
    return BudgetAxis(name=name, soft=soft, hard=max(hard, 0.0))


def _validate_budget_options(options: dict[str, Any]) -> None:
    for option_name, axis_name in (
        ("turn_budget", "turn"),
        ("walltime_budget", "walltime"),
        ("tool_call_budget", "tool_call"),
    ):
        if option_name in options:
            _reject_non_finite_axis_values(axis_name, options[option_name])


def _reject_non_finite_axis_values(name: str, value: Any) -> None:
    if isinstance(value, dict):
        candidates = (
            ("soft", value.get("soft", 0) or 0),
            ("hard", value.get("hard", value.get("limit", 0)) or 0),
        )
    elif isinstance(value, (list, tuple)) and len(value) >= 2:
        candidates = (("soft", value[0]), ("hard", value[1]))
    else:
        return
    for field, raw in candidates:
        try:
            numeric = float(raw)
        except (TypeError, ValueError):
            continue
        if not math.isfinite(numeric):
            raise PluginOptionError(f"{name} budget {field} must be a finite number")


def _axis_line(axis: BudgetAxis) -> str:
    unit = _UNITS[axis.name]
    if axis.hard <= 0:
        return f"- {unit}: a reminder every {axis.soft:g}"
    reminder = f"a reminder at {axis.soft:g}, " if axis.soft > 0 else ""
    return f"- {unit}: {reminder}the end at {axis.hard:g}"


def _format_alarm(axis_name: str, state: AlarmState, budgets: BudgetSet | None) -> str:
    axis = getattr(budgets, axis_name, None)
    used = f"{axis.used:g}" if axis is not None else "?"
    unit = _UNITS[axis_name]
    if axis is None or axis.hard <= 0:
        return (
            f"[budget] {used} {unit} used. Finish with a "
            "report of what you have, unless one more step settles the task."
        )
    spent = f"[budget] {used} of {axis.hard:g} {unit} used."
    match state:
        case AlarmState.SOFT:
            return f"{spent} Take only the steps the answer still needs."
        case AlarmState.HARD:
            return (
                f"{spent} Your tools have stopped: answer in text with what you have."
            )
        case _:
            return f"{spent} Give your answer now, short, without a tool."
