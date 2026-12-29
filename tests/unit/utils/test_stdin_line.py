"""Unit tests for :mod:`kohakuterrarium.utils.stdin_line`."""

import asyncio
import queue
import subprocess
import sys

import pytest

from kohakuterrarium.utils import stdin_line
from kohakuterrarium.utils.stdin_line import next_line


class _Keyboard:
    """A stdin whose lines come when the test types them."""

    def __init__(self):
        self.lines = queue.Queue()
        self.reads = 0

    def readline(self):
        self.reads += 1
        line = self.lines.get(timeout=10)
        if isinstance(line, BaseException):
            raise line
        return line


@pytest.fixture
def keyboard(monkeypatch):
    keyboard = _Keyboard()
    monkeypatch.setattr(sys, "stdin", keyboard)
    monkeypatch.setattr(stdin_line, "_left", [])
    return keyboard


@pytest.mark.parametrize("ended_by", ["stop", "cancel"])
async def test_the_line_of_a_read_given_up_on_goes_to_the_next_caller(
    keyboard, ended_by
):
    stopped = asyncio.Event()
    waiting = asyncio.create_task(next_line(keyboard.readline, stopped))
    await asyncio.sleep(0.02)
    if ended_by == "stop":
        stopped.set()
        assert await asyncio.wait_for(waiting, 10) is None
    else:
        waiting.cancel()
        with pytest.raises(asyncio.CancelledError):
            await asyncio.wait_for(waiting, 30)

    keyboard.lines.put("typed later\n")
    line = await asyncio.wait_for(next_line(keyboard.readline, asyncio.Event()), 30)
    assert line == "typed later\n"
    assert keyboard.reads == 1


async def test_a_read_given_up_on_belongs_to_its_own_stdin(keyboard, monkeypatch):
    stopped = asyncio.Event()
    stopped.set()
    assert await next_line(keyboard.readline, stopped) is None

    other = _Keyboard()
    other.lines.put("other\n")
    monkeypatch.setattr(sys, "stdin", other)
    assert await next_line(other.readline, asyncio.Event()) == "other\n"
    keyboard.lines.put("")


async def test_an_error_of_the_read_reaches_the_caller(keyboard):
    keyboard.lines.put(OSError("no console"))
    with pytest.raises(OSError, match="no console"):
        await next_line(keyboard.readline, asyncio.Event())


def test_the_encoding_of_the_system_is_known_where_python_uses_utf8():
    ask = "from kohakuterrarium.utils.file.text import encoding as e;"
    ask += "print(e.system_encoding())"
    said = [
        subprocess.check_output([sys.executable, "-X", f"utf8={mode}", "-c", ask])
        for mode in (0, 1)
    ]
    assert said[0].strip() and said[0] == said[1]
