"""``browser.settle``: when a page counts as quiet, and what bounds the wait."""

import asyncio

import pytest

from kohakuterrarium.browser.errors import (
    ContextDestroyedError,
    DriverDisconnectedError,
    DriverError,
    DriverTimeoutError,
    PageClosedError,
)
from kohakuterrarium.browser.settle import QUIET_JS, settle

GONE = ContextDestroyedError("gone")


class Page:
    """Answers ``evaluate`` from ``outcomes`` and ``wait_for_load`` with ``load``.

    An outcome is a value, an exception to raise, or ``hang``.
    """

    def __init__(self, *outcomes, load=None):
        self.outcomes = list(outcomes)
        self.load = load
        self.calls = []

    @staticmethod
    async def _end(outcome):
        if outcome == "hang":
            await asyncio.Event().wait()
        if isinstance(outcome, BaseException):
            raise outcome
        return outcome

    async def evaluate(self, expression, arg=None, *, ref=None, timeout):
        assert expression == QUIET_JS
        self.calls.append("evaluate")
        self.arg = arg
        return await self._end(self.outcomes.pop(0) if self.outcomes else "quiet")

    async def wait_for_load(self, timeout):
        self.calls.append("load")
        await self._end(self.load)


def event(is_set: bool) -> asyncio.Event:
    navigated = asyncio.Event()
    if is_set:
        navigated.set()
    return navigated


@pytest.mark.parametrize(
    "page,navigated,reason,moved,calls",
    [
        (Page("quiet"), False, "quiet", False, "evaluate"),
        (Page("cap"), False, "cap", False, "evaluate"),
        (Page("quiet"), True, "quiet", True, "load evaluate"),
        (Page(GONE, "quiet"), False, "quiet", True, "evaluate load evaluate"),
        (Page(*[GONE] * 5), False, "cap", True, "evaluate load " * 3),
        (Page("hang"), False, "cap", False, "evaluate"),
        (Page("quiet", load="hang"), True, "cap", True, "load"),
        (Page("quiet", load=DriverError("x")), True, "quiet", True, "load evaluate"),
        (Page("quiet", load=GONE), True, "quiet", True, "load evaluate"),
        (Page(DriverTimeoutError("x")), False, "cap", False, "evaluate"),
        (Page(DriverError("boom")), False, "error", False, "evaluate"),
        (Page({"weird": 1}), False, "error", False, "evaluate"),
    ],
    ids=[
        "quiet",
        "animated",
        "navigated",
        "navigates_meanwhile",
        "keeps_navigating",
        "hung_script",
        "hung_load",
        "failed_load",
        "interrupted_load",
        "script_timeout",
        "script_error",
        "odd_answer",
    ],
)
async def test_how_the_wait_ends(page, navigated, reason, moved, calls):
    result = await asyncio.wait_for(
        settle(page, event(navigated), grace=0.001, cap=0.3), 30
    )
    assert (result.reason, result.navigated) == (reason, moved)
    assert " ".join(page.calls).startswith(calls.strip())
    assert page.calls.count("evaluate") == calls.count("evaluate")


@pytest.mark.parametrize("during", ["script", "load"])
@pytest.mark.parametrize("error", [DriverDisconnectedError("x"), PageClosedError("x")])
async def test_a_lost_browser_or_tab_is_raised(error, during):
    page = Page(error) if during == "script" else Page("quiet", load=error)
    with pytest.raises(type(error)):
        await settle(page, event(during == "load"), grace=0.001, cap=1.0)


async def test_the_grace_is_waited_and_no_time_left_skips_the_script():
    page = Page("quiet")
    ticks = iter([0.0] + [5.0] * 9)
    result = await settle(
        page, event(False), grace=0.001, cap=2.0, clock=lambda: next(ticks)
    )
    assert result.reason == "cap" and page.calls == []
    waiting = asyncio.create_task(settle(page, event(False), grace=60, cap=90))
    await asyncio.sleep(0.02)
    assert page.calls == [] and not waiting.done()
    waiting.cancel()
    page = Page("quiet")
    await settle(page, event(False), grace=0.001, quiet_ms=150, cap=2.0)
    assert page.arg[0] == 150 and 1000 < page.arg[1] <= 2000
