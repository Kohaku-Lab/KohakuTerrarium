"""A Windows terminal ends with everything that ran in it."""

import asyncio
import json
import os
import re
import sys
import threading

import pytest
from fastapi import WebSocketDisconnect

from kohakuterrarium.studio.node.attach.pty import windows
from kohakuterrarium.studio.node.attach.pty.console_host import console_host_of

psutil = pytest.importorskip("psutil")

pytestmark = pytest.mark.skipif(not windows.has_conpty(), reason="ConPTY required")

WRITES_WITHOUT_END = """import os, sys
print(f"kt-{os.getpid()}-end", flush=True)
while True:
    sys.stdout.write("x" * 100 + "\\n")
"""


class _Client:
    """The browser's side of the terminal socket."""

    def __init__(self):
        self.shown = ""
        self._sent = asyncio.Queue()

    def type(self, text):
        self._sent.put_nowait({"type": "input", "data": text})

    def leave(self):
        self._sent.put_nowait(None)

    async def send_json(self, frame):
        self.shown += frame["data"]

    async def receive_text(self):
        if (message := await self._sent.get()) is None:
            raise WebSocketDisconnect()
        return json.dumps(message)


def _reading_threads():
    names = {t.ident: t.name for t in threading.enumerate()}
    return [
        names.get(ident)
        for ident, frame in sys._current_frames().items()
        if frame.f_code.co_filename == windows.__file__
        and frame.f_code.co_name in ("_blocking_read", "_drain")
    ]


class _AlwaysWaitingOutput:
    """A console whose reads always find output, so none can be cancelled."""

    def __init__(self, cols, rows):
        self._pty = _RealPTY(cols, rows)

    def __getattr__(self, name):
        return getattr(self._pty, name)

    def cancel_io(self):
        return True


_RealPTY = windows._WinPTY


async def _shown_pid(client):
    async with asyncio.timeout(40):
        while not (found := re.search(r"kt-(\d+)-end", client.shown)):
            await asyncio.sleep(0.05)
    return int(found[1])


@pytest.mark.parametrize("console", [_RealPTY, _AlwaysWaitingOutput])
async def test_leaving_ends_a_program_that_never_stops_writing(
    tmp_path, monkeypatch, console
):
    monkeypatch.setattr(windows, "_WinPTY", console)
    script = tmp_path / "writer.py"
    script.write_text(WRITES_WITHOUT_END, encoding="utf-8")
    client = _Client()
    session = asyncio.create_task(windows.conpty_session(client, str(tmp_path)))
    client.type(f'cmd /c ""{sys.executable}" "{script}""\r')
    writer = psutil.Process(await _shown_pid(client))

    client.leave()
    async with asyncio.timeout(4):
        await session
        while writer.is_running():
            await asyncio.sleep(0.05)
    assert _reading_threads() == []


async def test_the_host_of_a_shell_is_never_this_process_or_its_console(tmp_path):
    shell = windows._WinPTY(80, 24)
    shell.spawn(windows._find_shell(), cwd=str(tmp_path))
    before_it_attaches = console_host_of(shell.pid)
    async with asyncio.timeout(10):
        while (host := console_host_of(shell.pid)) is None:
            await asyncio.sleep(0.01)
    ours = {p.pid for p in [psutil.Process(), *psutil.Process().parents()]}

    assert before_it_attaches in (None, host)
    assert host not in ours
    assert psutil.Process(host).ppid() == os.getpid()
    assert console_host_of(os.getpid()) is None

    windows._stop(shell.pid)
    windows._stop(host)
    await asyncio.sleep(windows._RELEASE_SECONDS)
