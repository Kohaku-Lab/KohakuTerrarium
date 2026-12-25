"""Composition algebra core — protocol, operators, and combinators.

Composable asynchronous runnable algebra.

Operators and combinators share one module to avoid circular imports. Sequence,
parallel product, fallback, retry, routing, mapping, lists, rounds, time limits
and iteration all inherit the same operator surface.
"""

import asyncio
import contextvars
import inspect
from collections.abc import AsyncIterator, Callable, Coroutine, Iterable
from typing import Any, Protocol, runtime_checkable

from pydantic import BaseModel

from kohakuterrarium.compose.record import (
    FlowEnded,
    StepEvent,
    Trace,
    recorded_step,
    streamed,
    traced,
)
from kohakuterrarium.errors import FlowStoppedError, NotDoneError, TurnTimeoutError
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.timing.work_clock import WorkClock, within

logger = get_logger(__name__)

# Runnable protocol.


@runtime_checkable
class Runnable(Protocol):
    """Anything that takes input and produces output asynchronously."""

    async def run(self, input: Any) -> Any: ...


# Distinguishes an explicit feed value from normal iteration state.

_SENTINEL = object()

# Whether the value at hand comes from the caller and not from an earlier step.
_GIVEN: contextvars.ContextVar[bool] = contextvars.ContextVar(
    "kt_flow_value_given", default=True
)


def value_is_given() -> bool:
    """Whether the running step got what the caller of the flow handed in."""
    return _GIVEN.get()


async def _hand_on(step: "BaseRunnable", value: Any) -> Any:
    """Run ``step`` on what an earlier step returned."""
    token = _GIVEN.set(False)
    try:
        return await step.run(value)
    finally:
        _GIVEN.reset(token)


async def _end(tasks: Iterable[asyncio.Future[Any]]) -> None:
    """Cancel what still runs and wait until it has stopped."""
    for task in tasks:
        task.cancel()
    await asyncio.gather(*tasks, return_exceptions=True)


async def _together(work: Iterable[Coroutine[Any, Any, Any]]) -> list[Any]:
    """Run all at the same time; the first failure stops the others."""
    tasks = [asyncio.ensure_future(one) for one in work]
    try:
        return list(await asyncio.gather(*tasks))
    except BaseException:
        await _end(tasks)
        raise


# Operator surface.


class BaseRunnable:
    """Provide the shared sequence, product, fallback, and retry operators."""

    async def run(self, input: Any) -> Any:
        raise NotImplementedError

    async def __call__(self, input: Any) -> Any:
        """``await pipeline(x)`` is sugar for ``await pipeline.run(x)``."""
        return await self.run(input)

    def __rshift__(self, other: Any) -> "BaseRunnable":
        if isinstance(other, dict):
            routes = {
                k: v if isinstance(v, BaseRunnable) else Pure(v)
                for k, v in other.items()
                if callable(v) or isinstance(v, BaseRunnable)
            }
            return Sequence._flat(self, Router(routes))
        if isinstance(other, BaseRunnable):
            return Sequence._flat(self, other)
        if callable(other):
            return Sequence._flat(self, Pure(other))
        return NotImplemented

    def __rrshift__(self, other: Any) -> "BaseRunnable":
        if callable(other) and not isinstance(other, BaseRunnable):
            return Sequence._flat(Pure(other), self)
        return NotImplemented

    def __and__(self, other: Any) -> "BaseRunnable":
        if isinstance(other, BaseRunnable):
            return Product._flat(self, other)
        if callable(other):
            return Product._flat(self, Pure(other))
        return NotImplemented

    def __or__(self, other: Any) -> "BaseRunnable":
        if isinstance(other, BaseRunnable):
            return Fallback(self, other)
        if callable(other):
            return Fallback(self, Pure(other))
        return NotImplemented

    def __mul__(self, n: Any) -> "BaseRunnable":
        if isinstance(n, int) and n > 0:
            return Retry(self, n)
        return NotImplemented

    def __rmul__(self, n: Any) -> "BaseRunnable":
        return self.__mul__(n)

    def retry(
        self, max_attempts: int, *, backoff: float = 0.0, max_backoff: float = 30.0
    ) -> "BaseRunnable":
        """Retry with exponential backoff capped by ``max_backoff``."""
        return Retry(self, max_attempts, backoff=backoff, max_backoff=max_backoff)

    def iterate(self, initial_input: Any) -> "PipelineIterator":
        """Return an async iterator that feeds output back as input.

        Usage::

            async for result in pipeline.iterate("start"):
                if done(result):
                    break
        """
        return PipelineIterator(self, initial_input)

    def map(self, fn: Callable) -> "BaseRunnable":
        """Post-process output: ``self >> pure(fn)``."""
        return Sequence._flat(self, Pure(fn))

    def contramap(self, fn: Callable) -> "BaseRunnable":
        """Pre-process input: ``pure(fn) >> self``."""
        return Sequence._flat(Pure(fn), self)

    def fails_when(self, predicate: Callable[[Any], bool]) -> "BaseRunnable":
        """Convert predicate-matching output into a failure for composition."""
        return FailsWhen(self, predicate)

    def each(self, limit: int | None = None) -> "BaseRunnable":
        """Run once for every item of a list, ``limit`` at a time; returns a list."""
        return Each(self, limit)

    def until(
        self, done: Callable[[Any], Any], limit: int | None = None
    ) -> "BaseRunnable":
        """Repeat, each output being the next input, until ``done(output)`` is true.

        After ``limit`` rounds it raises :class:`~kohakuterrarium.errors.NotDoneError`.
        """
        return Until(self, done, limit)

    def within(self, seconds: float) -> "BaseRunnable":
        """Fail, and stop what runs, when there is no result after ``seconds``.

        The time a person takes to answer a question does not count.
        """
        return Within(self, seconds)

    def returns(self, kind: Any, *, tries: int = 3) -> "BaseRunnable":
        """Read the answer as ``kind``, for a creature or a sequence that ends with one."""
        raise TypeError(
            f"{type(self).__name__} gives no answer that could be asked for again; "
            "call returns() on the creature"
        )

    async def trace(self, input: Any) -> Trace:
        """Run the flow and return its value with the record of every step.

        A failure is in the record too: ``trace.value`` raises it.
        """
        return await traced(self, input)

    def stream(self, input: Any) -> AsyncIterator[StepEvent | FlowEnded]:
        """Run the flow and yield what its creatures do, then :class:`FlowEnded`.

        Use ``contextlib.aclosing`` when leaving the loop early.
        """
        return streamed(self, input)

    def __repr__(self) -> str:
        return f"<{type(self).__name__}>"


# Callable adapter.


class Pure(BaseRunnable):
    """Adapt a synchronous or asynchronous callable to ``Runnable``."""

    def __init__(self, fn: Any):
        if not callable(fn):
            raise TypeError(f"Pure requires a callable, got {type(fn)}")
        self._fn = fn
        self._name = getattr(fn, "__name__", None) or repr(fn)

    async def run(self, input: Any) -> Any:
        token = _GIVEN.set(True)
        try:
            with recorded_step(self._name, input) as step:
                result = self._fn(input)
                step.output = await result if inspect.isawaitable(result) else result
                return step.output
        finally:
            _GIVEN.reset(token)

    def __repr__(self) -> str:
        return f"<Pure {self._name}>"


# Lowercase alias supports inline composition with ordinary callables.
pure = Pure


# Sequential composition.


class Sequence(BaseRunnable):
    """Run steps in order, piping each output as the next input."""

    def __init__(self, *steps: BaseRunnable):
        self._steps: tuple[BaseRunnable, ...] = steps

    async def run(self, input: Any) -> Any:
        if not self._steps:
            return input
        opening, *others = self._steps
        result = await opening.run(input)
        for step in others:
            result = await _hand_on(step, result)
        return result

    def returns(self, kind: Any, *, tries: int = 3) -> "Sequence":
        *others, last = self._steps
        return Sequence(*others, last.returns(kind, tries=tries))

    @classmethod
    def _flat(cls, *parts: BaseRunnable) -> "Sequence":
        """Flatten nested sequences to keep execution and representation linear."""
        flat: list[BaseRunnable] = []
        for p in parts:
            if isinstance(p, Sequence):
                flat.extend(p._steps)
            else:
                flat.append(p)
        return cls(*flat)

    def __repr__(self) -> str:
        inner = " >> ".join(repr(s) for s in self._steps)
        return f"<Sequence {inner}>"


# Parallel composition.


class Product(BaseRunnable):
    """Run branches concurrently and cancel siblings after the first failure.

    Cancelled siblings are awaited so no detached task continues consuming
    resources after the product fails.
    """

    def __init__(self, *branches: BaseRunnable):
        self._branches: tuple[BaseRunnable, ...] = branches

    async def run(self, input: Any) -> tuple[Any, ...]:
        return tuple(await _together(branch.run(input) for branch in self._branches))

    @classmethod
    def _flat(cls, *parts: BaseRunnable) -> "Product":
        """Flatten nested products into one concurrent branch set."""
        flat: list[BaseRunnable] = []
        for p in parts:
            if isinstance(p, Product):
                flat.extend(p._branches)
            else:
                flat.append(p)
        return cls(*flat)

    def __repr__(self) -> str:
        inner = " & ".join(repr(b) for b in self._branches)
        return f"<Product {inner}>"


# Exception fallback.


class Fallback(BaseRunnable):
    """Run the fallback after a primary exception and preserve both failures."""

    def __init__(self, primary: BaseRunnable, fallback: BaseRunnable):
        self._primary = primary
        self._fallback = fallback

    async def run(self, input: Any) -> Any:
        try:
            return await self._primary.run(input)
        except FlowStoppedError:
            raise
        except Exception as primary_exc:
            logger.debug(
                "Fallback triggered",
                primary=repr(self._primary),
                fallback=repr(self._fallback),
                error=str(primary_exc),
            )
            try:
                return await self._fallback.run(input)
            except Exception as fallback_exc:
                raise fallback_exc from primary_exc

    def __repr__(self) -> str:
        return f"<Fallback {self._primary!r} | {self._fallback!r}>"


# Output predicate failure.


class FailsWhen(BaseRunnable):
    """Raise ``ValueError`` when a runnable's output matches a predicate."""

    def __init__(self, inner: BaseRunnable, predicate: Callable[[Any], Any]):
        self._inner = inner
        self._predicate = Pure(predicate)

    async def run(self, input: Any) -> Any:
        result = await self._inner.run(input)
        if await self._predicate.run(result):
            raise ValueError(f"FailsWhen predicate triggered on: {str(result)[:100]}")
        return result

    def __repr__(self) -> str:
        return f"<FailsWhen {self._inner!r}>"


# Retry composition.


class Retry(BaseRunnable):
    """Retry exceptions with optional capped exponential backoff."""

    def __init__(
        self,
        inner: BaseRunnable,
        max_attempts: int,
        *,
        backoff: float = 0.0,
        max_backoff: float = 30.0,
    ):
        self._inner = inner
        self._max_attempts = max_attempts
        self._backoff = backoff
        self._max_backoff = max_backoff

    async def run(self, input: Any) -> Any:
        last_error: Exception | None = None
        for attempt in range(1, self._max_attempts + 1):
            try:
                return await self._inner.run(input)
            except FlowStoppedError:
                raise
            except Exception as e:
                last_error = e
                logger.debug(
                    "Retry attempt failed",
                    attempt=attempt,
                    max=self._max_attempts,
                    error=str(e)[:200],
                )
                if self._backoff > 0 and attempt < self._max_attempts:
                    delay = min(self._backoff * (2 ** (attempt - 1)), self._max_backoff)
                    await asyncio.sleep(delay)
        raise last_error  # type: ignore[misc]

    def __repr__(self) -> str:
        return f"<Retry {self._inner!r} * {self._max_attempts}>"


# One run for every item.


class Each(BaseRunnable):
    """Run ``inner`` on every item of a list; the first failure stops the others."""

    def __init__(self, inner: BaseRunnable, limit: int | None = None):
        if limit is not None and limit < 1:
            raise ValueError(f"limit has to be 1 or more, got {limit}")
        self._inner = inner
        self._limit = limit

    async def run(self, input: Any) -> list[Any]:
        if isinstance(input, (str, bytes, BaseModel)):
            raise TypeError(f"each() needs a list of items, got {type(input).__name__}")
        if hasattr(input, "__aiter__"):
            items = [item async for item in input]
        else:
            items = list(input)
        gate = asyncio.Semaphore(self._limit or max(len(items), 1))

        async def one(item: Any) -> Any:
            async with gate:
                return await self._inner.run(item)

        return await _together(one(item) for item in items)

    def __repr__(self) -> str:
        return f"<Each {self._inner!r}>"


# Repetition until a condition holds.


class Until(BaseRunnable):
    """Feed the output of ``inner`` back into it until ``done`` accepts it."""

    def __init__(
        self,
        inner: BaseRunnable,
        done: Callable[[Any], Any],
        limit: int | None = None,
    ):
        if limit is not None and limit < 1:
            raise ValueError(f"limit has to be 1 or more, got {limit}")
        self._inner = inner
        self._done = done if isinstance(done, BaseRunnable) else Pure(done)
        self._limit = limit

    async def run(self, input: Any) -> Any:
        value = await self._inner.run(input)
        rounds = 1
        while not await _hand_on(self._done, value):
            if rounds == self._limit:
                raise NotDoneError(f"not done after {rounds} rounds", last=value)
            value = await _hand_on(self._inner, value)
            rounds += 1
        return value

    def __repr__(self) -> str:
        return f"<Until {self._inner!r}>"


# The first good result.


class First(BaseRunnable):
    """Run branches at the same time, return the first result and stop the others.

    A branch that fails is out of the race; the last failure is raised when all do.
    """

    def __init__(self, *branches: BaseRunnable):
        if not branches:
            raise TypeError("first() needs at least one step")
        self._branches = branches

    async def run(self, input: Any) -> Any:
        tasks = [asyncio.ensure_future(branch.run(input)) for branch in self._branches]
        running = set(tasks)
        failures: list[BaseException] = []
        try:
            while running:
                ended, running = await asyncio.wait(
                    running, return_when=asyncio.FIRST_COMPLETED
                )
                for task in (task for task in tasks if task in ended):
                    failure = task.exception()
                    if failure is None:
                        return task.result()
                    if isinstance(failure, FlowStoppedError):
                        raise failure
                    failures.append(failure)
        finally:
            await _end(tasks)
        raise failures[-1]

    def __repr__(self) -> str:
        return f"<First {', '.join(repr(b) for b in self._branches)}>"


def first(*branches: Any) -> First:
    """Ask all at the same time and take the first answer; plain functions allowed.

    Usage::

        quick = first(factory(config, llm="fast"), factory(config, llm="other"))
        answer = await quick("What causes rain?")
    """
    return First(*(b if isinstance(b, BaseRunnable) else Pure(b) for b in branches))


# A limit on time.


class Within(BaseRunnable):
    """Raise ``TurnTimeoutError`` when ``inner`` takes longer than ``seconds``."""

    def __init__(self, inner: BaseRunnable, seconds: float):
        if seconds <= 0:
            raise ValueError(f"seconds has to be above 0, got {seconds}")
        self._inner = inner
        self._seconds = seconds

    async def run(self, input: Any) -> Any:
        clock = WorkClock()
        try:
            return await within(self._inner.run(input), self._seconds, clock=clock)
        except asyncio.TimeoutError as exc:
            if clock.spent < self._seconds:
                raise
            raise TurnTimeoutError(f"no result within {self._seconds:g} s") from exc

    def __repr__(self) -> str:
        return f"<Within {self._inner!r} {self._seconds:g} s>"


# Keyed routing.


class Router(BaseRunnable):
    """Route keyed input to a branch, using ``_default`` as the catch-all."""

    def __init__(self, routes: dict[str, BaseRunnable]):
        self._routes = dict(routes)
        self._default = self._routes.pop("_default", None)

    async def run(self, input: Any) -> Any:
        if isinstance(input, tuple) and len(input) == 2:
            key, payload = input
        else:
            key = input
            payload = input

        branch = self._routes.get(str(key))
        if branch is None:
            if self._default is not None:
                branch = self._default
            else:
                available = ", ".join(sorted(self._routes))
                raise KeyError(f"No route for key {key!r}. Available: {available}")
        return await branch.run(payload)

    def __repr__(self) -> str:
        keys = list(self._routes)
        if self._default:
            keys.append("_default")
        return f"<Router [{', '.join(keys)}]>"


# Feedback iteration.


class PipelineIterator:
    """Async iterator that repeatedly runs a pipeline, feeding output back."""

    def __init__(self, pipeline: BaseRunnable, initial_input: Any):
        self._pipeline = pipeline
        self._next_input = initial_input
        self._override: Any = _SENTINEL
        self._fed_back = False

    def feed(self, value: Any) -> None:
        """Override the next input instead of feeding back the previous output."""
        self._override = value

    def __aiter__(self) -> "PipelineIterator":
        return self

    async def __anext__(self) -> Any:
        if self._override is not _SENTINEL:
            inp = self._override
            self._override = _SENTINEL
            self._fed_back = False
        else:
            inp = self._next_input
        if self._fed_back:
            result = await _hand_on(self._pipeline, inp)
        else:
            result = await self._pipeline.run(inp)
        self._next_input = result
        self._fed_back = True
        return result
