"""Progress reports from a long operation to whoever started it.

The sink travels in a context variable, so work moved to a thread with
``asyncio.to_thread`` reports to the same listener. A sink may be called from
any thread.
"""

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from functools import partial

from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

ProgressSink = Callable[[str, int | None, int | None], None]

_sink: ContextVar[ProgressSink | None] = ContextVar("kt_progress_sink", default=None)

_work: ContextVar[Callable[[float], None] | None] = ContextVar(
    "kt_counted_work", default=None
)


def report_progress(
    phase: str, done: int | None = None, total: int | None = None
) -> None:
    """Tell the current listener, if any, where the running operation stands."""
    _tell(_sink.get(), phase, done, total)


def reporter() -> ProgressSink:
    """:func:`report_progress` to the listener of now, wherever it is called later."""
    return partial(_tell, _sink.get())


def _tell(
    sink: ProgressSink | None,
    phase: str,
    done: int | None = None,
    total: int | None = None,
) -> None:
    if sink is None:
        return
    try:
        sink(phase, done, total)
    except Exception as exc:  # noqa: BLE001 - a listener never fails the work
        logger.debug("Progress listener failed", error=str(exc))


@contextmanager
def progress_sink(sink: ProgressSink) -> Iterator[None]:
    """Route progress reported inside the block, and by tasks it starts, to ``sink``."""
    token = _sink.set(sink)
    try:
        yield
    finally:
        _sink.reset(token)


@contextmanager
def counted_work(tell: Callable[[float], None]) -> Iterator[None]:
    """Call ``tell`` with the share of the block's work that is over, 0 to 1.

    The work says it with :func:`work_done`; it need not know that it is counted.
    """
    token = _work.set(tell)
    try:
        yield
    finally:
        _work.reset(token)


@contextmanager
def work_part(start: float, end: float) -> Iterator[None]:
    """Count the work of the block as the way from ``start`` to ``end`` of the whole."""
    tell = _work.get()
    if tell is None:
        yield
        return
    with counted_work(lambda share: tell(start + (end - start) * share)):
        yield
    tell(end)


def work_done(done: int, total: int) -> None:
    """Say how much of the running work is over, to whoever counts it."""
    tell = _work.get()
    if tell is not None and total > 0:
        tell(done / total)
