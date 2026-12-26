"""A shell line that a user runs beside a creature: read by a cursor while it goes on, until it
ends or the user stops it."""

import asyncio
import contextlib
import sys
from pathlib import Path
from typing import Any

from kohakuterrarium.builtins.tools.subprocess.newest_output import NewestOutput
from kohakuterrarium.builtins.tools.subprocess.shell_utils import windows_process_kwargs
from kohakuterrarium.builtins.tools.subprocess.terminal import TerminalCommand

EVERY = 0.1
# a line that writes more than is kept is read again at once
IN_A_HURRY = 0.01
# how often the file of a program that a finished line left behind is looked at
LEFT_BEHIND_EVERY = 5.0


class UserLine:
    """``apart``: without the terminal of KT, as in a server, where nobody sits at it."""

    def __init__(self, line: str, folder: str, apart: bool = False) -> None:
        self.text, self._folder, self._apart = line, folder, apart
        self._output: NewestOutput | None = None
        self._stopping = asyncio.Event()
        self._news = asyncio.Event()
        self._ended: dict[str, Any] | None = None
        self._over = False

    @property
    def is_running(self) -> bool:
        """Whether it goes on, or a program it started does."""
        return not self._over

    def stop(self) -> None:
        self._stopping.set()

    async def news(self, after: int, seconds: float) -> dict[str, Any]:
        """The output from character ``after`` on, and how the line stands; waits at most
        so long until there is something new."""
        part = self._part(after)
        if part["running"] and part["cursor"] == after:
            self._news.clear()
            with contextlib.suppress(asyncio.TimeoutError):
                await asyncio.wait_for(self._news.wait(), seconds)
            part = self._part(after)
        return part

    def _part(self, after: int) -> dict[str, Any]:
        start, text = self._output.since(after) if self._output else (0, "")
        how = {"running": True} if self._ended is None else self._ended
        return {"start": start, "text": text, "cursor": start + len(text), **how}

    def _end(self, **how: Any) -> None:
        self._ended = {"running": False, **how}
        self._news.set()

    async def run(self) -> None:
        """Runs the line, and then looks after what it left behind. Cancelled, it ends it."""
        try:
            await self._run()
        except OSError as exc:
            self._end(error=str(exc))
        except asyncio.CancelledError:
            self._end(stopped=True)
            raise
        finally:
            self._over = True
            if self._output is not None:
                self._output.close()

    async def _run(self) -> None:
        if not Path(self._folder).is_dir():
            raise OSError(f"the folder {self._folder} is not there")
        if self._stopping.is_set():
            self._end(stopped=True, left=[])
            return
        output = self._output = NewestOutput()
        try:
            command = await self._start(output)
        finally:
            output.started()
        try:
            stopped = await self._follow(command, output)
            left = await command.end() if stopped else []
        except asyncio.CancelledError:
            await command.end()
            raise
        output.read(ended=True)
        if stopped:
            self._end(stopped=True, left=left)
        else:
            self._end(code=command.process.returncode)
        while command.runs():
            await asyncio.sleep(LEFT_BEHIND_EVERY)
            output.read()

    async def _start(self, output: NewestOutput) -> TerminalCommand:
        options: dict[str, Any] = {}
        if self._apart and sys.platform == "win32":
            options = windows_process_kwargs()
        elif self._apart:
            options = {"start_new_session": True}
        return await TerminalCommand.start(
            self.text,
            cwd=self._folder,
            stdout=output.writer,
            stderr=asyncio.subprocess.STDOUT,
            **options,
        )

    async def _follow(self, command: TerminalCommand, output: NewestOutput) -> bool:
        """Takes in what it writes until it ends; whether the user stopped it."""
        ends = asyncio.ensure_future(command.process.wait())
        stops = asyncio.ensure_future(self._stopping.wait())
        try:
            pause = EVERY
            while not (ends.done() or stops.done()):
                await asyncio.wait(
                    {ends, stops}, timeout=pause, return_when=asyncio.FIRST_COMPLETED
                )
                before = output.text.end
                pause = IN_A_HURRY if output.read() else EVERY
                if output.text.end != before:
                    self._news.set()
            return not ends.done()
        finally:
            ends.cancel()
            stops.cancel()
