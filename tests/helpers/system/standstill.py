"""A test that stands still where its time limit does not reach ends its process, and its
report says where every thread stood.

On Linux and macOS the limit is a signal. It comes once, and Python looks at it between
two of its own steps only: a library that waits, or what waits while a test that was over
its limit is put away, would hold up the whole run for ever.
"""

import faulthandler
import os
import sys
import tempfile
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
import pytest_timeout

_FILE = "kt_standstill_file"
# After the limit of a test, for putting it away; after the last test, for the run to end.
_GRACE_SECONDS = float(os.environ.get("KT_TEST_GRACE_SECONDS", 60))
_END_SECONDS = 180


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


class _Watch:
    def __init__(self, out: Any, alone: bool) -> None:
        self._out, self._alone = out, alone

    @pytest.hookimpl(wrapper=True, tryfirst=True)
    def pytest_runtest_protocol(self, item: pytest.Item) -> Iterator[None]:
        limit = pytest_timeout._get_item_settings(item).timeout
        if limit and not pytest_timeout.is_debugging():
            self._end_after(limit + _GRACE_SECONDS)
        try:
            return (yield)
        finally:
            faulthandler.cancel_dump_traceback_later()

    @pytest.hookimpl(trylast=True)
    def pytest_exception_interact(self, node: pytest.Item | pytest.Collector) -> None:
        # Pytest itself stops the watch here, for who looks at the fault in a debugger.
        if not node.config.option.usepdb and not pytest_timeout.is_debugging():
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
