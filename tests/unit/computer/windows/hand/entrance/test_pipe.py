"""A program started with its entrance: orders, answers, and what happens to it when
the one that started it ends."""

import asyncio
import subprocess
import sys
from pathlib import Path

import psutil
import pytest

from kohakuterrarium.computer.windows.hand.entrance.pipe import (
    Entrance,
    EntranceClosedError,
    EntranceError,
)

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="pipes of Windows")

# As a browser does, it ends itself when the other side of its entrance is gone.
PROGRAM = """
import json, msvcrt, os, sys
pipes = next(a for a in sys.argv if a.startswith("--remote-debugging-io-pipes="))
reads, writes = (msvcrt.open_osfhandle(int(h), 0) for h in pipes.split("=")[1].split(","))
rest = b""
while part := os.read(reads, 4096):
    *whole, rest = (rest + part).split(b"\\0")
    for order in map(json.loads, whole):
        answer = {"id": order["id"], "result": {"pid": os.getpid(), **order["params"]}}
        if order["method"] == "Fail":
            answer = {"id": order["id"], "error": {"message": "no such thing"}}
        if order["method"] == "End":
            os._exit(0)
        told = b'{"method": "Told"}\\0' + json.dumps(answer).encode() + b"\\0"
        os.write(writes, told)
"""
STARTER = """
import asyncio, os, sys
from pathlib import Path
from kohakuterrarium.computer.windows.hand.entrance.pipe import Entrance
async def main():
    entrance = Entrance.start(Path(sys.argv[1]), "", Path(sys.argv[1]).parent)
    print((await entrance.ask("Hello"))["pid"], flush=True)
    os._exit(0)
asyncio.run(main())
"""


@pytest.fixture
def program(tmp_path) -> Path:
    (tmp_path / "program.py").write_text(PROGRAM, "utf-8")
    started = tmp_path / "program.cmd"
    code = tmp_path / "program.py"
    started.write_text(f'@"{sys.executable}" "{code}" %*\n', "mbcs")
    return started


async def test_each_order_gets_its_own_answer_until_the_program_ends(program):
    entrance = Entrance.start(program, "", program.parent)
    said = await asyncio.gather(*(entrance.ask("Hello", n=n) for n in range(20)))
    assert [answer["n"] for answer in said] == list(range(20))
    with pytest.raises(EntranceError, match="no such thing"):
        await entrance.ask("Fail")
    with pytest.raises(EntranceClosedError):
        await entrance.ask("End")
    assert not entrance.open
    entrance.process.wait(10)


def test_the_program_goes_on_when_the_one_that_started_it_is_gone(program):
    said = subprocess.run(
        [sys.executable, "-c", STARTER, str(program)],
        capture_output=True,
        text=True,
        timeout=60,
    )
    started = psutil.Process(int(said.stdout))
    try:
        with pytest.raises(psutil.TimeoutExpired):
            started.wait(1)
    finally:
        parents = started.parents()[:1]
        for process in (started, *parents):
            process.kill()
