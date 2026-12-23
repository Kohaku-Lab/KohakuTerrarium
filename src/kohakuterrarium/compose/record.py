"""The record of one run of a flow: its steps, their turns, and both as they happen."""

import asyncio
import contextvars
import time
from collections.abc import AsyncIterator, Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import Any, Protocol

from kohakuterrarium.core.turn import TurnEnded, TurnEvent, TurnResult
from kohakuterrarium.llm.cost import add_cost

_TOKENS = ("prompt_tokens", "completion_tokens", "cached_tokens", "total_tokens")
_PREVIEW = 80


class _Flow(Protocol):
    async def run(self, input: Any) -> Any: ...


@dataclass
class StepRecord:
    """One step of a run: a function that was called or a creature that was asked.

    ``turns`` holds what a creature did in it, more than one when an answer of
    the wrong form was asked for again.
    """

    name: str
    input: Any
    output: Any = None
    error: BaseException | None = None
    turns: list[TurnResult] = field(default_factory=list)
    duration_s: float = 0.0
    _runs: "tuple[_Run, ...]" = field(default=(), repr=False, compare=False)

    @property
    def usage(self) -> dict[str, Any]:
        """Tokens and cost of the step's turns, sub-agents included."""
        return _sum(_spent(turn) for turn in self.turns)

    def report(self, event: TurnEvent) -> None:
        """Pass on what the creature of this step just did."""
        if isinstance(event, TurnEnded):
            self.turns.append(event.result)
        for run in self._runs:
            if run.emit is not None:
                run.emit(StepEvent(self, event))


@dataclass
class Trace:
    """A finished run of a flow: its value, or why there is none, and every step."""

    steps: list[StepRecord] = field(default_factory=list)
    error: Exception | None = None
    duration_s: float = 0.0
    _value: Any = field(default=None, repr=False)

    @property
    def ok(self) -> bool:
        return self.error is None

    @property
    def value(self) -> Any:
        """What the flow returned; raises what it failed with."""
        if self.error is not None:
            raise self.error
        return self._value

    @property
    def usage(self) -> dict[str, Any]:
        """Tokens and cost of the whole run, sub-agents included."""
        return _sum(step.usage for step in self.steps)

    @property
    def tokens(self) -> int:
        return self.usage["total_tokens"]

    def __str__(self) -> str:
        """One line for each step, and one for the whole."""
        lines = []
        for step in self.steps:
            came = f"failed: {step.error!r}" if step.error else _short(step.output)
            used = f", {step.usage['total_tokens']} tokens" if step.turns else ""
            lines.append(
                f"{step.name}  {step.duration_s:.1f} s{used}: "
                f"{_short(step.input)} -> {came}"
            )
        end = "ok" if self.ok else f"failed: {self.error!r}"
        lines.append(f"{end}  {self.duration_s:.1f} s, {self.tokens} tokens")
        return "\n".join(lines)


@dataclass
class StepEvent:
    """Something a creature did in ``step`` while the flow runs."""

    step: StepRecord
    event: TurnEvent


@dataclass
class FlowEnded:
    """The last event of a streamed flow, with its record."""

    trace: Trace


@dataclass
class _Run:
    steps: list[StepRecord]
    emit: Callable[[StepEvent], None] | None = None


_RUNS: contextvars.ContextVar[tuple[_Run, ...]] = contextvars.ContextVar(
    "kt_flow_runs", default=()
)


@contextmanager
def recorded_step(name: str, input: Any) -> Iterator[StepRecord]:
    """Record the block as a step of every run it is part of."""
    step = StepRecord(name, input, _runs=_RUNS.get())
    for run in step._runs:
        run.steps.append(step)
    started = time.monotonic()
    try:
        yield step
    except BaseException as exc:
        step.error = exc
        raise
    finally:
        step.duration_s = time.monotonic() - started


async def traced(
    flow: _Flow, input: Any, emit: Callable[[StepEvent], None] | None = None
) -> Trace:
    """Run ``flow`` and return its record, also when it fails."""
    trace = Trace()
    token = _RUNS.set((*_RUNS.get(), _Run(trace.steps, emit)))
    started = time.monotonic()
    try:
        trace._value = await flow.run(input)
    except Exception as exc:
        trace.error = exc
    finally:
        _RUNS.reset(token)
        trace.duration_s = time.monotonic() - started
    return trace


async def streamed(flow: _Flow, input: Any) -> AsyncIterator[StepEvent | FlowEnded]:
    """Run ``flow`` and yield what its creatures do; closing it early stops them."""
    events: asyncio.Queue[StepEvent | None] = asyncio.Queue()
    task = asyncio.create_task(traced(flow, input, events.put_nowait))
    task.add_done_callback(lambda _: events.put_nowait(None))
    try:
        while (event := await events.get()) is not None:
            yield event
        yield FlowEnded(await task)
    finally:
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)


def _spent(turn: TurnResult) -> dict[str, Any]:
    """The creature's own requests of a turn and the last report of each sub-agent."""
    own: list[dict[str, Any]] = []
    children: dict[str, dict[str, Any]] = {}
    for activity in turn.activities:
        if activity.kind == "turn_token_usage":
            own.append(activity.metadata)
        elif activity.kind.startswith("subagent_"):
            job = str(activity.metadata.get("job_id") or "")
            known = children.get(job, {}).get("total_tokens") or 0
            if (activity.metadata.get("total_tokens") or 0) > known:
                children[job] = activity.metadata
    return _sum([*own, *children.values()])


def _sum(parts: Any) -> dict[str, Any]:
    total: dict[str, Any] = dict.fromkeys(_TOKENS, 0)
    for part in parts:
        for name in _TOKENS:
            total[name] += int(part.get(name) or 0)
        add_cost(total, part)
    return total


def _short(value: Any) -> str:
    text = " ".join(str(value).split())
    return text if len(text) <= _PREVIEW else f"{text[: _PREVIEW - 1]}…"
