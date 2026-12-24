"""``!command``: a shell line of the user, in the creature's folder. It runs until it ends or
the user stops it, and is one of the creature's jobs meanwhile."""

import asyncio
import uuid
from typing import TYPE_CHECKING, Any

from kohakuterrarium.builtins.ktui.attach import working_dir
from kohakuterrarium.builtins.ktui.format import clock, one_line
from kohakuterrarium.builtins.ktui.plain import Plain
from kohakuterrarium.builtins.ktui.view_state import Job
from kohakuterrarium.builtins.ktui.words import say
from kohakuterrarium.builtins.tools.subprocess.newest_output import NewestOutput
from kohakuterrarium.builtins.tools.subprocess.terminal import TerminalCommand

if TYPE_CHECKING:
    from kohakuterrarium.builtins.ktui.shell import Entry, KtuiShell

EVERY = 0.1
# a command that writes more than is kept is read again at once
IN_A_HURRY = 0.01
# how often the file of a program that a finished command left behind is looked at
LEFT_BEHIND_EVERY = 5.0


class UserCommand:
    def __init__(self, shell: "KtuiShell", entry: "Entry", line: str) -> None:
        self.shell, self.entry, self.line = shell, entry, line
        self.job = Job(
            f"shell:{uuid.uuid4().hex[:8]}",
            "!",
            "tool",
            one_line(line, 80),
            args={"command": line},
            by_user=self,
        )
        self._output: NewestOutput | None = None
        self._plain = Plain()
        self._read = 0
        self._stopping = asyncio.Event()

    @property
    def title(self) -> str:
        """``!npm run dev``"""
        return f"!{one_line(self.line, 30)}"

    def stop(self) -> None:
        self._stopping.set()

    def output(self, after: int | None) -> dict[str, Any]:
        """The output from character ``after`` on, as ``job_output`` gives that of a call."""
        start, text = self._output.since(after) if self._output else (0, "")
        return {
            "text": text,
            "start": start,
            "cursor": start + len(text),
            "live": True,
            "running": self.job.ended is None,
            "error": None,
        }

    async def run(self) -> None:
        view, job = self.entry.view, self.job
        view.jobs[job.job_id] = job
        view.render("command_start", job.job_id, self.line)
        self.shell.refresh()
        status, error = "error", ""
        try:
            status, error = await self._run()
        except OSError as exc:
            error = str(exc)
        finally:
            view.end_job(job.job_id, status)
        whole = self.output(None)["text"]
        view.render("command_end", job, status, error, Plain()(whole))
        self.shell.refresh()

    async def _run(self) -> tuple[str, str]:
        """How it ended, and what there is to say about that."""
        agent = self.entry.agent
        cwd = working_dir(agent)
        if not cwd.is_dir():
            raise OSError(
                say(
                    "the folder {folder} is not on this computer, where ! runs",
                    # as its own machine writes it
                    folder=getattr(agent, "pwd", "") or cwd,
                )
            )
        output = self._output = NewestOutput()
        try:
            try:
                command = await TerminalCommand.start(
                    self.line,
                    cwd=str(cwd),
                    stdout=output.writer,
                    stderr=asyncio.subprocess.STDOUT,
                )
            finally:
                output.started()
            try:
                stopped = await self._follow(command)
                left = await command.end() if stopped else []
            except asyncio.CancelledError:
                await command.end()
                raise
            self._show()
        except BaseException:
            output.close()
            raise
        if command.runs():
            self.shell.spawn(_look_after(command, output))
        else:
            output.close()
        if stopped:
            names = say("still running: {names}", names=", ".join(left))
            return "interrupted", names if left else ""
        code = command.process.returncode
        return ("error", say("exit {code}", code=code)) if code else ("ok", "")

    async def _follow(self, command: TerminalCommand) -> bool:
        """Shows what it writes until it ends; whether the user stopped it."""
        ends = asyncio.ensure_future(command.process.wait())
        stops = asyncio.ensure_future(self._stopping.wait())
        try:
            pause = EVERY
            while not (ends.done() or stops.done()):
                await asyncio.wait(
                    {ends, stops}, timeout=pause, return_when=asyncio.FIRST_COMPLETED
                )
                pause = IN_A_HURRY if self._show() else EVERY
            return not ends.done()
        finally:
            ends.cancel()
            stops.cancel()

    def _show(self) -> bool:
        """What is new, in the cell; whether more came than is kept."""
        cut = self._output.read()
        start, text = self._output.since(self._read)
        gap = start > self._read
        self._read = start + len(text)
        self.entry.view.render(
            "command_output", self.job.job_id, self._plain(text), gap, self._about()
        )
        return cut

    def _about(self) -> str:
        """That it runs, and what stops it."""
        if self._stopping.is_set():
            return say("stopping {name}", name=self.title)
        last = self.shell.last_command(self.entry) is self
        how = say("{keys} stops it", keys="esc esc" if last else "ctrl+b")
        return f"{say('running {time}', time=clock(self.job.took()))} · {how}"


async def _look_after(command: TerminalCommand, output: NewestOutput) -> None:
    """Keeps the file of what a command left behind small, as long as ktui is open."""
    try:
        while command.runs():
            output.read()
            await asyncio.sleep(LEFT_BEHIND_EVERY)
    finally:
        output.close()
