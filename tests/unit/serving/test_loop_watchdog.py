"""Unit tests for :mod:`kohakuterrarium.serving.loop_watchdog`.

A planted stall holds the loop until the watchdog has logged it. Tests that plant
a finished stall use a threshold of ``WAIT``, so the machine adds none of its own.
"""

import asyncio
import gc
import logging
import queue
import selectors
import socket
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import pytest

from kohakuterrarium.serving import loop_watchdog
from kohakuterrarium.errors import HeldUpError
from kohakuterrarium.serving.loop_watchdog import LoopWatchdog, WatchdogSettings
from kohakuterrarium.utils.loop_steps import KT_FOLDER, Part, in_steps
from tests.helpers.waiting import wait_until_sync

WAIT = 20
RUNNING = "Event loop is not responding"
MISSED = "Event loop did not respond for a while"
OVER = "Event loop responds again"


class _Records(logging.Handler):
    """The watchdog's records, with a wait for the next one of a kind."""

    def __init__(self) -> None:
        super().__init__()
        self.seen: list[logging.LogRecord] = []
        self._changed = threading.Condition()

    def emit(self, record: logging.LogRecord) -> None:
        with self._changed:
            self.seen.append(record)
            self._changed.notify_all()

    def named(self, message: str) -> list[logging.LogRecord]:
        return [r for r in self.seen if r.getMessage() == message]

    def wait_for(self, message: str, count: int = 1) -> logging.LogRecord:
        with self._changed:
            done = lambda: len(self.named(message)) >= count  # noqa: E731
            assert self._changed.wait_for(done, WAIT), [
                r.getMessage() for r in self.seen
            ]
            return self.named(message)[count - 1]


@pytest.fixture
def records():
    handler = _Records()
    loop_watchdog.logger.addHandler(handler)
    yield handler
    loop_watchdog.logger.removeHandler(handler)


@pytest.fixture
async def watch():
    started = []

    def start(threshold=0.03, log_every=0.0, end_after=0.0):
        watchdog = LoopWatchdog(WatchdogSettings(threshold, log_every, end_after))
        watchdog.start()
        started.append(watchdog)
        return watchdog

    yield start
    for watchdog in started:
        watchdog.stop()
    for watcher in _watchers():
        await asyncio.to_thread(watcher.join, WAIT)


def _busy() -> str:
    return LoopWatchdog()._busy_threads(sys._current_frames())


async def _until(condition):
    """Let the loop run until ``condition`` holds."""
    deadline = time.monotonic() + WAIT
    while not condition():
        assert time.monotonic() < deadline, "the watchdog did not get there"
        await asyncio.sleep(0.005)


def _tool_that_blocks(records, api_key, count=1):
    """Stand in for a tool that never awaits."""
    return records.wait_for(RUNNING, count)


def _watchers():
    return [t for t in threading.enumerate() if t.name == "kt-watchdog"]


class TestLoopWatchdog:
    async def test_a_stall_is_logged_while_it_lasts_with_the_blocking_code(
        self, watch, records
    ):
        watch()
        await asyncio.sleep(0)
        record = _tool_that_blocks(records, "sk-very-secret")
        stack = record.loop_stack.split(" > ")
        assert any(place.endswith(":_tool_that_blocks") for place in stack)
        assert stack[-1].split(":")[0].endswith("threading.py")
        assert record.levelno == logging.WARNING
        assert record.stalled_ms >= 30
        over = await asyncio.to_thread(records.wait_for, OVER)
        assert over.stalled_ms >= record.stalled_ms
        written = " ".join(str(vars(r)) for r in records.seen)
        assert "sk-very-secret" not in written and "api_key" not in written

    async def test_a_loop_that_responds_logs_nothing(self, watch, records):
        watchdog = watch(threshold=WAIT)
        for _ in range(3):
            beat = watchdog._beat
            watchdog._tick()
            assert watchdog._beat > beat
        await asyncio.sleep(0.05)
        assert records.seen == []

    async def test_a_long_stall_is_logged_again(self, watch, records):
        watch()
        await asyncio.sleep(0)
        later = _tool_that_blocks(records, "k", count=3)
        assert later.stalled_ms > records.named(RUNNING)[0].stalled_ms

    async def test_stalls_soon_after_a_logged_one_are_only_counted(
        self, watch, records
    ):
        watchdog = watch(threshold=WAIT, log_every=3600)
        watchdog._missed = 5.0
        await asyncio.to_thread(records.wait_for, MISSED)
        for count in (1, 2):
            watchdog._missed = 5.0
            await _until(lambda: watchdog._unlogged == count)
        assert len(records.seen) == 1
        watchdog._next_log = 0.0
        watchdog._missed = 6.0
        record = await asyncio.to_thread(records.wait_for, MISSED, 2)
        assert (record.stalled_ms, record.stalls_not_logged) == (6000, 2)
        assert watchdog._unlogged == 0

    async def test_a_stall_that_ends_while_another_is_being_logged_is_kept(
        self, watch, records, monkeypatch
    ):
        watchdog = watch()
        warn = loop_watchdog.logger.warning

        def slow_warning(message, **fields):
            warn(message, **fields)
            if message == OVER and not records.named(MISSED):
                watchdog._missed = 7.0

        monkeypatch.setattr(loop_watchdog.logger, "warning", slow_warning)
        await asyncio.sleep(0)
        _tool_that_blocks(records, "k")
        await _until(
            lambda: any(getattr(r, "stalled_ms", 0) == 7000 for r in records.seen)
        )

    async def test_a_stall_that_held_the_watching_thread_names_busy_threads(
        self, watch, records
    ):
        """Code that keeps the interpreter lock also keeps the watcher from running."""
        watchdog = watch(threshold=WAIT)
        running, stop = threading.Event(), threading.Event()

        def crunch():
            running.set()
            while not stop.is_set():
                sum(range(50))

        thread = threading.Thread(target=crunch, name="cruncher")
        thread.start()
        try:
            await asyncio.to_thread(running.wait, WAIT)
            watchdog._missed = 1.5
            record = await asyncio.to_thread(records.wait_for, MISSED)
        finally:
            stop.set()
            thread.join()
        assert record.stalled_ms == 1500
        assert "cruncher: " in record.busy_threads
        assert not hasattr(record, "loop_stack")

    def test_a_running_thread_is_busy_wherever_it_is_looked_at(self):
        """Its innermost frame is often a short call into a module that also waits."""
        stop = threading.Event()

        def crunch():
            while not stop.is_set():
                pass

        thread = threading.Thread(target=crunch, name="cruncher")
        thread.start()
        interval = sys.getswitchinterval()
        sys.setswitchinterval(0.0005)
        try:
            looks = []
            for _ in range(200):
                time.sleep(0.0005)  # lets the other thread move on
                looks.append(_busy())
        finally:
            sys.setswitchinterval(interval)
            stop.set()
            thread.join()
        assert [look for look in looks if "cruncher: " not in look] == []

    def test_threads_that_wait_are_not_busy(self):
        done, mine, theirs = threading.Event(), *socket.socketpair()

        def select():
            with selectors.DefaultSelector() as selector:
                selector.register(mine, selectors.EVENT_READ)
                selector.select()

        def loop():
            asyncio.run(asyncio.to_thread(done.wait))

        jobs: queue.Queue = queue.Queue()
        first = threading.Thread(target=done.wait, name="blocked-event")
        waits = {"queue": jobs.get, "join": first.join, "select": select, "loop": loop}
        threads = [first] + [
            threading.Thread(target=wait, name=f"blocked-{name}")
            for name, wait in waits.items()
        ]
        with ThreadPoolExecutor(1, thread_name_prefix="blocked-pool") as pool:
            pool.submit(int).result()
            for thread in threads:
                thread.start()
            try:
                wait_until_sync(lambda: "blocked-" not in _busy(), timeout=WAIT)
            finally:
                done.set()
                jobs.put(None)
                theirs.send(b"x")
                for thread in threads:
                    thread.join(WAIT)
                mine.close()
                theirs.close()

    async def test_a_collection_pause_is_reported(self, watch, records):
        watchdog = watch(threshold=0.03)
        await asyncio.sleep(0)
        watchdog._on_gc("start", {})
        records.wait_for(RUNNING)
        watchdog._on_gc("stop", {})
        records.wait_for(RUNNING, len(records.seen) + 2)
        assert max(r.gc_pause_ms for r in records.named(RUNNING)) > 0

    async def test_stop_leaves_nothing_behind(self, records):
        before = list(gc.callbacks), len(_watchers())
        watchdog = LoopWatchdog(WatchdogSettings(0.03, 0))
        watchdog.stop()
        watchdog = LoopWatchdog(WatchdogSettings(0.03, 0))
        watchdog.start()
        watchdog.start()
        assert len(_watchers()) == before[1] + 1
        assert len(gc.callbacks) == len(before[0]) + 1
        watcher = _watchers()[-1]
        watchdog.stop()
        watchdog.stop()
        await asyncio.to_thread(watcher.join, WAIT)
        assert (list(gc.callbacks), len(_watchers())) == before

    async def test_a_zero_threshold_turns_it_off(self):
        before = list(gc.callbacks), len(_watchers())
        LoopWatchdog(WatchdogSettings(threshold=0)).start()
        assert (list(gc.callbacks), len(_watchers())) == before

    def test_the_thread_ends_with_its_loop(self, records):
        async def leave_running():
            LoopWatchdog(WatchdogSettings(0.03, 0)).start()
            return _watchers()[-1]

        before = list(gc.callbacks)
        watcher = asyncio.run(leave_running())
        watcher.join(WAIT)
        assert not watcher.is_alive()
        assert gc.callbacks == before


async def test_a_package_is_ended_in_its_own_code_only(watch, records):
    """What it calls in KT comes to its end first, a write of a session for example."""
    code = (
        "def save(until, saved):\n"
        "    while time.monotonic() < until: pass\n"
        "    saved.append('whole')\n"
    )
    of_kt: dict = {"time": time}
    exec(compile(code, f"{KT_FOLDER}saving.py", "exec"), of_kt)
    saved: list[str] = []

    async def of_package():
        await asyncio.sleep(0)
        of_kt["save"](time.monotonic() + 0.6, saved)
        while True:
            pass

    watch(end_after=0.2)
    await asyncio.sleep(0)
    with pytest.raises(HeldUpError, match="test_loop_watchdog.py"):
        await in_steps(Part("scan", object()), of_package)
    assert saved == ["whole"]
    assert {one.held_by for one in records.named(RUNNING)} == {"scan"}
    await asyncio.sleep(0.05)


class TestSettings:
    @pytest.mark.parametrize(
        ("threshold", "every", "expected"),
        [
            ("", "", (0.5, 10)),
            ("250", "2.5", (0.25, 2.5)),
            ("0", "0", (0, 0)),
            ("1", "", (0.02, 10)),
            ("soon", "-3", (0.5, 10)),
            ("inf", "nan", (0.5, 10)),
        ],
    )
    def test_from_env(self, monkeypatch, threshold, every, expected):
        monkeypatch.setenv("KT_LOOP_STALL_MS", threshold)
        monkeypatch.setenv("KT_LOOP_STALL_LOG_SECONDS", every)
        settings = WatchdogSettings.from_env()
        assert (settings.threshold, settings.log_every) == expected
        assert settings.end_after == 60
        monkeypatch.setenv("KT_LOOP_END_SECONDS", "0")
        assert WatchdogSettings.from_env().end_after == 0


@pytest.mark.parametrize(
    ("path", "shown"),
    [
        ("C:\\Users\\someone\\env\\Lib\\site-packages\\pkg\\a.py", "pkg/a.py"),
        (
            "/home/someone/work/src/kohakuterrarium/core/b.py",
            "kohakuterrarium/core/b.py",
        ),
        ("/usr/lib/python3.13/json/encoder.py", "python3.13/json/encoder.py"),
        ("/home/someone/tools/custom.py", "custom.py"),
        ("<string>", "<string>"),
    ],
)
def test_a_position_never_names_the_folders_above_the_package(path, shown):
    scope: dict = {"sys": __import__("sys")}
    exec(compile("def here():\n    return sys._getframe()", path, "exec"), scope)
    assert loop_watchdog._place(scope["here"]()) == f"{shown}:2:here"
