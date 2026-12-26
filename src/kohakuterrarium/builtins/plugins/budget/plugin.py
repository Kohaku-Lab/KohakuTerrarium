"""Track runtime budgets and gate work after configured hard limits.

Turn, walltime, tool-call and cost axes are optional. The plugin owns accounting,
alarm injection, and tool or sub-agent blocking without host-level budget state.
What the session has cost is KT's own record of it, so it is right after a resume.
"""

import math
import time
from typing import Any

from kohakuterrarium.builtins.plugins.budget.command import MoreCommand
from kohakuterrarium.builtins.plugins.budget.money import (
    default_uncounted,
    next_step,
    reached,
    whole_turns,
    who_spent,
    without_price,
)
from kohakuterrarium.core.budget import AlarmState, BudgetAxis, BudgetSet, dollars
from kohakuterrarium.core.conversation.file_note import MONEY_NOT_COUNTED
from kohakuterrarium.core.conversation.slips import beside_newest
from kohakuterrarium.llm.cost import add_cost, no_cost, paid_usd
from kohakuterrarium.modules.plugin.base import (
    BasePlugin,
    PluginBlockError,
    PluginContext,
)
from kohakuterrarium.modules.plugin.calls import StopTurn
from kohakuterrarium.modules.plugin.option_validation import PluginOptionError
from kohakuterrarium.session.store.records.plugin_state import NOT_IN_FORKS

_UNITS = {"turn": "model calls", "walltime": "seconds", "tool_call": "tool calls"}
_AXES = (*_UNITS, "cost")
_OPTIONS = tuple(f"{name}_budget" for name in _AXES)
_HARD = frozenset({AlarmState.HARD, AlarmState.CRASH})
# The saved states: what the user allowed beyond the limit, and which notes were shown.
_MORE, _TOLD = f"{NOT_IN_FORKS}cost_more", "cost_told"


class BudgetPlugin(BasePlugin):
    """Self-contained multi-axis runtime budget enforcement."""

    name = "budget"
    description = (
        "Limits turns, tool calls, time and money: a reminder first, then the end."
    )
    # Budget gates run before most user plugins to prevent downstream side effects.
    priority = 5
    kept_by_creature = frozenset({"cost_budget"})
    not_for_buds = frozenset({_MORE, _TOLD})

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
            "cost_budget": {
                "type": "dict",
                "default": None,
                "placeholder": '{"soft": 4, "hard": 5}',
                "doc": (
                    "US dollars that the session costs, with its sub-agents, /btw and "
                    "the creatures it spawned: {soft: N, hard: M}. At soft the creature is "
                    "reminded, at hard the turns of all of them end and the user can "
                    "let them go on. Tokens without a known price or paid by a "
                    "subscription are not counted."
                ),
            },
        }

    def __init__(
        self,
        *,
        turn_budget: Any = None,
        walltime_budget: Any = None,
        tool_call_budget: Any = None,
        cost_budget: Any = None,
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
        if cost_budget is not None and "cost_budget" not in opts:
            opts["cost_budget"] = cost_budget
        self.options = {name: opts.get(name) for name in _OPTIONS}
        _validate_budget_options(self.options)
        self._turn_started_at: float | None = None
        self._pending: list[tuple[str, AlarmState]] = []
        self._retained_axes: dict[str, BudgetAxis] = {}
        self._context: PluginContext | None = None
        # What it cost with those below it, the dollars of these alone, and their names.
        self._cost = no_cost()
        self._team, self._who = 0.0, ""
        # What the user allowed beyond the money limit ``_more_of``.
        self._more = 0.0
        self._more_of = _limits(self.options["cost_budget"])
        self._told: list[list[str]] = []
        self.refresh_options()

    def refresh_options(self) -> None:
        """Update limits without losing already-accounted usage."""
        if (limits := _limits(self.options.get("cost_budget"))) != self._more_of:
            self._more_of = limits
            if not self._recall_more():
                self._allow(0.0)
        budgets = _build_budget_set(self.options, self._more)
        previous = getattr(self, "_budgets", None)
        retained = dict(self._retained_axes)
        changed: set[str] = set()
        alarms: list[tuple[str, AlarmState]] = []
        for name in _AXES:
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
            _build_budget_set(candidate, 0.0)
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
        bud_of, buds = self._apart()
        return {
            "configured": True,
            "axes": budgets.snapshot(),
            "hard_walled": budgets.is_hard_walled(),
            "uncounted": without_price(self._cost) if budgets.cost else [],
            "whole_turns": bool(budgets.cost and self._whole_turns()),
            "team": self._team if budgets.cost else 0.0,
            "who": self._who if budgets.cost else "",
            "bud_of": bud_of,
            "buds": buds,
        }

    async def on_load(self, context: PluginContext) -> None:
        self._context = context
        if self._recall_more():
            self.refresh_options()
        self._told = [list(one) for one in context.get_state(_TOLD) or ()]

    # ── money ────────────────────────────────────────────────────────

    async def on_agent_start(self) -> None:
        self._tell_uncounted(again=True)
        await self._count_money()

    async def on_session_attach(self) -> None:
        await self._count_money()

    async def on_request(self) -> StopTurn | None:
        """End the turn, that of a sub-agent too, once the money is used up."""
        await self._count_money()
        self._tell_uncounted()
        axis = self._reached()
        if axis is None:
            return None
        return reached(axis, self._more_of[1], self._team, self._who)

    async def on_turn_end(self, event: Any, interrupted: bool) -> None:
        await self._count_money()

    def allow_more(self) -> bool:
        axis = self._reached()
        if axis is None:
            return False
        self._allow(self._more + next_step(axis.used, axis.hard, self._more_of[1]))
        self.refresh_options()
        self.ui_emit("state", self.ui_state())
        return True

    def money_limit(self) -> dict[str, float] | None:
        axis = self._budgets.cost if self._budgets is not None else None
        if axis is None or axis.hard <= 0:
            return None
        return {"soft": axis.soft, "hard": axis.hard}

    def contribute_user_commands(self) -> dict[str, Any]:
        return {"more": MoreCommand()}

    def gaps(self) -> list[dict[str, Any]]:
        """What the money limit does not reach, for its creature or for a new one."""
        if self._budgets is None or self._budgets.cost is None:
            return []
        bud_of, buds = self._apart()
        context = self._context
        model, why = context.uncounted if context is not None else default_uncounted()
        found = [(f"cost_{why}", [model])] if why else []
        if (whole := self._whole_turns()) is not None:
            found.append(("cost_turn", whole))
        if bud_of:
            found.append(("cost_bud_of", [bud_of]))
        if buds:
            found.append(("cost_buds", buds))
        return [{"what": w, "names": names, "first": True} for w, names in found]

    def _apart(self) -> tuple[str, list[str]]:
        """Whose bud the creature is, and its own buds, when it has a money limit."""
        if self._context is None or self._budgets is None or self._budgets.cost is None:
            return "", []
        return self._context.counted_apart

    def _whole_turns(self) -> list[str] | None:
        context = self._context
        return whole_turns(context.host_agent if context is not None else None)

    async def _count_money(self) -> None:
        if self._context is None or self._budgets is None or self._budgets.cost is None:
            return
        team = await self._context.team_costs()
        self._cost = await self._context.cost()
        for _name, cost in team:
            add_cost(self._cost, cost)
        paid = [(name, paid_usd(cost)) for name, cost in team]
        self._team, self._who = sum(each for _name, each in paid), who_spent(paid)
        self._budgets.spend(paid_usd(self._cost))
        self._pending.extend(self._budgets.drain_alarms())
        self.ui_emit("state", self.ui_state())

    def _reached(self) -> BudgetAxis | None:
        """The money axis once its limit is reached."""
        axis = self._budgets.cost if self._budgets is not None else None
        return axis if axis is not None and axis.last_alarm in _HARD else None

    def _recall_more(self) -> bool:
        """Take from the session what was allowed beyond the limits as they are now."""
        saved = self._context.get_state(_MORE) if self._context is not None else None
        if not isinstance(saved, dict) or saved.get("of") != self._more_of:
            return False
        self._more = float(saved.get("more") or 0)
        return True

    def _allow(self, more: float) -> None:
        self._more = more
        if self._context is not None:
            self._context.set_state(_MORE, {"more": more, "of": self._more_of})

    def _tell_uncounted(self, again: bool = False) -> None:
        """Say once in the session which money is not counted, for its model ``again``."""
        if self._context is None or self._budgets is None or self._budgets.cost is None:
            return
        model, why = self._context.uncounted
        notes = [[model, why]] if why else []
        known = {one[1] for one in (*self._told, *notes)}
        notes += [["", one] for one in without_price(self._cost) if one not in known]
        fresh = [n for n in notes if n not in self._told or (again and n[0])]
        for model, why in fresh:
            note = {"kind": MONEY_NOT_COUNTED, "model": model, "why": why}
            self._context.tell_user(note)
        if fresh:
            self._told += [note for note in fresh if note not in self._told]
            self._context.set_state(_TOLD, self._told)

    def get_prompt_content(self, context: PluginContext) -> str | None:  # noqa: ARG002
        budgets = self._budgets
        if budgets is None:
            return None
        axes = [
            axis
            for axis in (budgets.turn, budgets.walltime, budgets.tool_call)
            if axis is not None
        ]
        if not axes and budgets.cost is None:
            return None
        lines = [
            "## Your budget",
            "",
            "Your work is counted, and a note tells you when it reaches a mark:",
            "",
            *(_axis_line(axis) for axis in axes),
        ]
        if budgets.cost is not None:
            lines.append(_money_line(budgets.cost))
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
        await self._count_money()
        if self._budgets is not None and self._budgets.is_hard_walled():
            raise PluginBlockError(
                f"{_used_up(self._budgets)}\nTools are no longer available; "
                "return your final text answer."
            )
        return None

    async def post_tool_execute(self, result: Any, **kwargs: Any) -> None:
        if self._budgets is not None:
            self._budgets.tick(tool_calls=1)
            self._pending.extend(self._budgets.drain_alarms())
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
    limit = f"${dollars(axis.hard)}" if name == "cost" else f"{axis.hard:g}"
    amount = f"{limit} {_UNITS[name]}" if name in _UNITS else limit
    return (
        f"Budget exhausted: the limit of {amount} is reached "
        f"(option {name}_budget of the plugin budget)."
    )


def _build_budget_set(opts: dict[str, Any], more: float) -> BudgetSet | None:
    """The axes that ``opts`` sets; the money limits are ``more`` than they say."""
    axes = {name: _axis_from_option(name, opts.get(f"{name}_budget")) for name in _AXES}
    if (cost := axes["cost"]) is not None and more:
        cost.soft += more if cost.soft > 0 else 0
        cost.hard += more if cost.hard > 0 else 0
    return BudgetSet(**axes) if any(axes.values()) else None


def _limits(value: Any) -> list[float]:
    """The ``soft`` and ``hard`` that an option sets; 0 where there is none."""
    if isinstance(value, dict):
        soft = value.get("soft", 0)
        hard = value.get("hard", value.get("limit", 0))
    elif isinstance(value, (list, tuple)) and len(value) >= 2:
        soft, hard = value[:2]
    else:
        return [0.0, 0.0]
    return [max(float(soft or 0), 0.0), max(float(hard or 0), 0.0)]


def _axis_from_option(name: str, value: Any) -> BudgetAxis | None:
    soft, hard = _limits(value)
    if not soft and not hard:
        return None
    return BudgetAxis(name=name, soft=soft, hard=hard)


def _validate_budget_options(options: dict[str, Any]) -> None:
    for axis_name, option_name in zip(_AXES, _OPTIONS):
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


def _money_line(axis: BudgetAxis) -> str:
    what = (
        "- US dollars this session costs, your sub-agents and the creatures you "
        "spawned included"
    )
    if axis.hard <= 0:
        return f"{what}: a reminder every ${dollars(axis.soft)}"
    reminder = f"a reminder at ${dollars(axis.soft)}, " if axis.soft > 0 else ""
    return (
        f"{what}: {reminder}the turns of all of you end at ${dollars(axis.hard)}, and "
        "only the user can let you go on"
    )


def _money_alarm(axis: BudgetAxis) -> str:
    used = f"${dollars(axis.used)}"
    if axis.hard <= 0:
        return (
            f"[budget] This session has cost {used} so far. Finish with a report of "
            "what you have, unless one more step settles the task."
        )
    return (
        f"[budget] This session has cost {used} of the ${dollars(axis.hard)} it may "
        "cost. Take only the steps the answer still needs: at the limit your turn ends."
    )


def _format_alarm(axis_name: str, state: AlarmState, budgets: BudgetSet | None) -> str:
    axis = getattr(budgets, axis_name, None)
    if axis_name == "cost" and axis is not None:
        return _money_alarm(axis)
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
