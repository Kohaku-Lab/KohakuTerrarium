"""Let work wait now and then where it crosses a thread or a process, the same way for one seed."""

import asyncio
import functools
import importlib.abc
import importlib.util
import os
import random
import sys
import threading
import time
from collections import Counter

_SEED = os.environ.get("KT_SLOW_DELAYS", "")
_sleep, _async_sleep = time.sleep, asyncio.sleep
_count: Counter = Counter()
# All waits of one test in one process together: it is to meet another order, no other load.
_MOST = 12.0
_spent: Counter = Counter()


def seconds(kind, what=""):
    """How long the next crossing of this kind waits; mostly not at all."""
    test = os.environ.get("PYTEST_CURRENT_TEST")
    if not test:
        return 0.0
    if _spent[test] >= _MOST:
        return 0.0
    key = (test, kind, what)
    _count[key] += 1
    dice = random.Random(f"{_SEED}|{key}|{_count[key]}")
    chance = dice.random()
    if chance < 0.004:
        wait = 2.0
    elif chance < 0.12:
        wait = 0.2 * dice.random()
    else:
        return 0.0
    _spent[test] += wait
    return wait


def block(kind, what=""):
    if wait := seconds(kind, what):
        _sleep(wait)


async def pause(kind, what=""):
    if wait := seconds(kind, what):
        await _async_sleep(wait)


def _name(func):
    while isinstance(func, functools.partial):
        func = (
            func.args[0]
            if getattr(func.func, "__name__", "") == "run" and func.args
            else func.func
        )
    return getattr(func, "__qualname__", type(func).__name__)


def _after(original, kind):
    @functools.wraps(original)
    async def call(*args, **kwargs):
        result = await original(*args, **kwargs)
        await pause(kind)
        return result

    return call


class _Later(importlib.abc.MetaPathFinder):
    """Change a module once somebody imports it."""

    def __init__(self, changes):
        self.changes = changes

    def find_spec(self, name, path, target=None):
        change = self.changes.pop(name, None)
        if change is None:
            return None
        spec = importlib.util.find_spec(name)
        if spec is None or spec.loader is None:
            return spec
        run = spec.loader.exec_module

        def exec_module(module):
            run(module)
            change(module)

        spec.loader.exec_module = exec_module
        return spec


def _sends(name, method="send"):
    def change(module):
        kind = getattr(module, name)
        setattr(kind, method, _after(getattr(kind, method), "socket"))

    return change


def install():
    base = asyncio.base_events.BaseEventLoop
    in_executor, soon = base.run_in_executor, base.call_soon_threadsafe

    def run_in_executor(self, executor, func, *args):
        what = _name(func)
        if what.endswith("wait_inner"):
            # Textual's sleep: it waits on handles that a cancel closes at once.
            return in_executor(self, executor, func, *args)

        @functools.wraps(func, assigned=())
        def slowly(*given):
            block("before", what)
            try:
                return func(*given)
            finally:
                block("after", what)

        return in_executor(self, executor, slowly, *args)

    def call_soon_threadsafe(self, callback, *args, context=None):
        if self._thread_id != threading.get_ident():
            block("handed over", _name(callback))
        return soon(self, callback, *args, context=context)

    base.run_in_executor = run_in_executor
    base.call_soon_threadsafe = call_soon_threadsafe

    wait_for_data = asyncio.StreamReader._wait_for_data

    async def _wait_for_data(self, *args):
        await wait_for_data(self, *args)
        await pause("output")

    asyncio.StreamReader._wait_for_data = _wait_for_data
    base.subprocess_exec = _after(base.subprocess_exec, "started")
    base.subprocess_shell = _after(base.subprocess_shell, "started")

    start = threading.Thread.start

    def slow_start(self):
        # pytest's own watch over a test is no part of it.
        if (
            not self.name.startswith("pytest_timeout")
            and type(self).__module__ != "pytest_timeout"
        ):
            run = self.run

            def later():
                block("thread", _name(run))
                run()

            self.run = later
        return start(self)

    threading.Thread.start = slow_start
    sys.meta_path.insert(
        0,
        _Later(
            {
                "starlette.websockets": _sends("WebSocket"),
                "websockets.asyncio.connection": _sends("Connection"),
            }
        ),
    )
