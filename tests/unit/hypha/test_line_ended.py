"""A line through a program that has ended, on the event loop a server has on Linux and macOS."""

import sys

import pytest

from kohakuterrarium.hypha.errors import LineError
from kohakuterrarium.hypha.lines.program import ProgramLine

uvloop = pytest.importorskip("uvloop")


def test_only_reading_tells_that_the_program_ended():
    async def talk() -> None:
        line = await ProgramLine.start([sys.executable, "-c", ""], LineError)
        with pytest.raises(EOFError):
            await line.read(1)
        await line.close()
        line.write(b"took")
        await line.drain()

    uvloop.run(talk())
