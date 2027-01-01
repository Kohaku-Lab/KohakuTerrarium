"""No test holds up a run for ever, and the report of one that waits says where.

On Linux and macOS the limit of a test is a signal that raises where Python is just then.
In a step of a background task the event loop keeps that to itself, and the test waits on:
so the signal comes again. It does not reach a library that waits: a while later the
process ends, and the report tells where every thread stood.
"""

import asyncio
import faulthandler
import os
import signal
import sys
import tempfile
import threading
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
import pytest_timeout

_FILE = "kt_standstill_file"
# After the limit of a test, for putting it away; for a report, and after the last test.
_GRACE_SECONDS = float(os.environ.get("KT_TEST_GRACE_SECONDS", 60))
_END_SECONDS = 180
_AGAIN_SECONDS = _GRACE_SECONDS / 6
# Asked once: a test may play another system.
_HAS_SIGNALS = hasattr(signal, "setitimer")


def install(config: pytest.Config) -> None:
    """Watch the tests of this process, and read what its xdist workers left."""
    worker = getattr(config, "workerinput", None)
    if worker is None:
        config.pluginmanager.register(_Controller(), "kt-standstills")
        # The error stream itself, which no capture takes away.
        out = os.fdopen(os.dup(sys.__stderr__.fileno()), "w", encoding="utf-8")
    else:
        out = open(worker[_FILE], "w", encoding="utf-8")
    config.pluginmanager.register(_Watch(out, alone=worker is None), "kt-watch")
    if pytest_timeout.timeout_sigalrm is not _over_its_limit:
        pytest_timeout.timeout_sigalrm = _over_its_limit


_fail_now = pytest_timeout.timeout_sigalrm


def _over_its_limit(item: pytest.Item, settings: Any) -> None:
    __tracebackhide__ = True
    # Between its parts pytest writes the report, which this would spoil.
    if _Watch.in_a_part:
        print(waiting_tasks(), file=sys.stderr)
        _fail_now(item, settings)


def waiting_tasks() -> str:
    """Where each task of the event loop that the main thread runs waits."""
    told: list[str] = []
    frame = sys._current_frames().get(threading.main_thread().ident)
    while frame is not None:
        loop = frame.f_locals.get("self")
        if frame.f_code.co_name == "run_forever" and isinstance(
            loop, asyncio.AbstractEventLoop
        ):
            for task in asyncio.all_tasks(loop):
                told += [f"\nTask {task.get_name()}:", *_awaited(task.get_coro())]
        frame = frame.f_back
    return "\n".join(told)


def _awaited(at: Any) -> Iterator[str]:
    """The line where ``at`` stands, then that of what it waits for, and so on."""
    while at is not None:
        kind = next((k for k in ("cr", "gi", "ag") if hasattr(at, f"{k}_frame")), None)
        frame = getattr(at, f"{kind}_frame", None)
        if frame is None:
            return
        code = frame.f_code
        yield f'  File "{code.co_filename}", line {frame.f_lineno}, in {code.co_name}'
        at = getattr(at, "gi_yieldfrom" if kind == "gi" else f"{kind}_await")


class _Watch:
    in_a_part = False

    def __init__(self, out: Any, alone: bool) -> None:
        self._out, self._alone = out, alone

    @pytest.hookimpl(wrapper=True, tryfirst=True)
    def pytest_runtest_protocol(self, item: pytest.Item) -> Iterator[None]:
        self._end_past_limit_of(item)
        try:
            return (yield)
        finally:
            faulthandler.cancel_dump_traceback_later()

    def _end_past_limit_of(self, item: pytest.Item) -> None:
        limit = pytest_timeout._get_item_settings(item).timeout
        if limit and not pytest_timeout.is_debugging():
            self._end_after(limit + _GRACE_SECONDS)

    @pytest.hookimpl(wrapper=True, tryfirst=True)
    def pytest_runtest_makereport(
        self, item: pytest.Item, call: pytest.CallInfo
    ) -> Iterator[None]:
        """The time that pytest takes to write a fault down is not that of the test."""
        if call.excinfo is None or pytest_timeout.is_debugging():
            return (yield)
        self._end_after(_END_SECONDS)
        try:
            return (yield)
        finally:
            self._end_past_limit_of(item)

    @pytest.hookimpl(wrapper=True, tryfirst=True)
    def pytest_runtest_setup(self) -> Iterator[None]:
        self._come_again()
        return (yield from self._part())

    @pytest.hookimpl(wrapper=True, tryfirst=True)
    def pytest_runtest_call(self) -> Iterator[None]:
        return (yield from self._part())

    @pytest.hookimpl(wrapper=True, tryfirst=True)
    def pytest_runtest_teardown(self) -> Iterator[None]:
        return (yield from self._part())

    @staticmethod
    def _come_again() -> None:
        if _HAS_SIGNALS:
            left, again = signal.getitimer(signal.ITIMER_REAL)
            if left and not again:
                signal.setitimer(signal.ITIMER_REAL, left, _AGAIN_SECONDS)

    @staticmethod
    def _part() -> Iterator[None]:
        _Watch.in_a_part = True
        try:
            return (yield)
        finally:
            _Watch.in_a_part = False

    @pytest.hookimpl(trylast=True)
    def pytest_exception_interact(self, node: pytest.Item | pytest.Collector) -> None:
        # Here every limit ends, for who looks at the fault in a debugger.
        if (
            isinstance(node, pytest.Item)
            and not node.config.option.usepdb
            and not pytest_timeout.is_debugging()
        ):
            settings = pytest_timeout._get_item_settings(node)
            if settings.timeout and not settings.func_only:
                again = settings._replace(timeout=_GRACE_SECONDS / 2)
                node.ihook.pytest_timeout_set_timer(item=node, settings=again)
                self._come_again()
                self._end_after(_GRACE_SECONDS)

    @pytest.hookimpl(tryfirst=True)
    def pytest_sessionfinish(self) -> None:
        # Whoever started a worker ends it.
        if self._alone:
            self._end_after(_END_SECONDS)

    def _end_after(self, seconds: float) -> None:
        faulthandler.dump_traceback_later(seconds, file=self._out, exit=True)


class _Controller:
    """The xdist controller's side: tells a standstill from a crash."""

    def __init__(self) -> None:
        self._folder = tempfile.TemporaryDirectory(
            prefix="kt-test-standstills-", ignore_cleanup_errors=True
        )

    def _file(self, node: Any) -> Path:
        return Path(self._folder.name, f"{node.gateway.id}.txt")

    @pytest.hookimpl(optionalhook=True)
    def pytest_configure_node(self, node: Any) -> None:
        node.workerinput[_FILE] = str(self._file(node))

    @pytest.hookimpl(optionalhook=True)
    def pytest_handlecrashitem(self, crashitem: str, report: Any) -> None:
        stood = self._file(report.node).read_text("utf-8", "replace")
        if stood:
            report.longrepr = f"Stood still past its limit: {crashitem}\n{stood}"

    def pytest_unconfigure(self) -> None:
        self._folder.cleanup()
