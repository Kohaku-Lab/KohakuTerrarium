"""``cli/stopped.py``: how a command ends that Ctrl+C stops."""

import asyncio
import signal

from kohakuterrarium.cli.resume.resume import _in_server
from kohakuterrarium.cli.stopped import INTERRUPTED, StoppedRun


def test_ctrl_c_just_as_a_loop_begins_is_an_interruption(monkeypatch, capsys):
    """``asyncio.run`` has its handler then, and forgets that it was called."""
    install, pressed = signal.signal, []

    def pressed_at_once(number, handler):
        before = install(number, handler)
        if number == signal.SIGINT and not pressed:
            pressed.append(number)
            signal.raise_signal(signal.SIGINT)
        return before

    async def reads_a_line():
        await asyncio.sleep(20)

    monkeypatch.setattr(signal, "signal", pressed_at_once)
    stopped = StoppedRun(by_script=True)
    assert _in_server(stopped, lambda: asyncio.run(reads_a_line())) == INTERRUPTED
    assert pressed and capsys.readouterr().err.strip() == "Interrupted"
