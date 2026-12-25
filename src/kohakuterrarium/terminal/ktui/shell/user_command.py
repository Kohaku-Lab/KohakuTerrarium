"""``!command``: a shell line of the user, in the creature's folder and on its computer. It
runs until it ends or the user stops it, and is one of the creature's jobs meanwhile."""

import asyncio
import uuid
from collections.abc import Awaitable, Callable
from typing import TYPE_CHECKING, Any, Protocol

from kohakuterrarium.builtins.tools.subprocess.newest_output import NewestText
from kohakuterrarium.builtins.tools.subprocess.user_line import UserLine
from kohakuterrarium.terminal.ktui.format import clock, one_line
from kohakuterrarium.terminal.ktui.plain import Plain
from kohakuterrarium.terminal.ktui.shell.attach import working_dir
from kohakuterrarium.terminal.ktui.view.state import Job
from kohakuterrarium.terminal.ktui.words import said_by_server, say

if TYPE_CHECKING:
    from kohakuterrarium.terminal.ktui.shell.shell import Entry, KtuiShell

# how often what is shown of its time is looked at
EVERY = 0.5


class Running(Protocol):
    """A line that runs, here or in a server."""

    async def start(self) -> str:
        """Starts it; the name of its computer when that is another one."""

    async def news(self, after: int) -> dict[str, Any]:
        """As :meth:`UserLine.news` gives it."""

    def stop(self) -> None: ...

    def leave(self) -> None:
        """ktui goes: the line ends."""


class _Here:
    def __init__(
        self, line: str, folder: str, spawn: Callable[[Awaitable], Any]
    ) -> None:
        self._line = UserLine(line, folder)
        self._spawn = spawn
        self.stop = self._line.stop

    async def start(self) -> str:
        self._spawn(self._line.run())
        return ""

    async def news(self, after: int) -> dict[str, Any]:
        return await self._line.news(after, EVERY)

    def leave(self) -> None:
        """What runs it is stopped with all that ktui does."""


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
        agent = entry.agent
        in_server = getattr(agent, "shell_line", None)
        self._runs: Running = (
            _Here(line, str(working_dir(agent)), shell.spawn)
            if in_server is None
            else in_server(line)
        )
        self._output = NewestText()
        self._plain = Plain()
        self._stops = False

    @property
    def title(self) -> str:
        """``!npm run dev``"""
        return f"!{one_line(self.line, 30)}"

    def stop(self) -> None:
        self._stops = True
        self._runs.stop()

    def output(self, after: int | None) -> dict[str, Any]:
        """The output from character ``after`` on, as ``job_output`` gives that of a call."""
        start, text = self._output.since(after)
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
        except (OSError, RuntimeError) as exc:
            error = str(exc)
        except asyncio.CancelledError:
            self._runs.leave()
            raise
        finally:
            view.end_job(job.job_id, status)
        whole = self.output(None)["text"]
        view.render("command_end", job, status, error, Plain()(whole))
        self.shell.refresh()

    async def _run(self) -> tuple[str, str]:
        """How it ended, and what there is to say about that."""
        if machine := await self._runs.start():
            self.entry.view.render("command_on", self.job.job_id, machine)
        while True:
            part = await self._next()
            self._show(part)
            if part["running"]:
                continue
            if part.get("error"):
                return "error", said_by_server(part["error"])
            if part.get("stopped"):
                left = ", ".join(part.get("left") or ())
                return "interrupted", (
                    say("still running: {names}", names=left) if left else ""
                )
            code = part.get("code")
            return ("error", say("exit {code}", code=code)) if code else ("ok", "")

    async def _next(self) -> dict[str, Any]:
        """What is new; the time that is shown goes on while that is waited for."""
        asked = asyncio.ensure_future(self._runs.news(self._output.end))
        try:
            while not (await asyncio.wait({asked}, timeout=EVERY))[0]:
                self._show(None)
            return asked.result()
        finally:
            asked.cancel()

    def _show(self, part: dict[str, Any] | None) -> None:
        """What is new, in the cell."""
        gap, text = False, ""
        if part is not None:
            gap, text = part["start"] > self._output.end, part["text"]
            if gap:
                self._output.skip(part["start"] - self._output.end)
            self._output.add(text)
        self.entry.view.render(
            "command_output", self.job.job_id, self._plain(text), gap, self._about()
        )

    def _about(self) -> str:
        """That it runs, and what stops it."""
        if self._stops:
            return say("stopping {name}", name=self.title)
        if self.job.away:
            return self.job.where
        last = self.shell.last_command(self.entry) is self
        how = say("{keys} stops it", keys="esc esc" if last else "ctrl+b")
        return f"{say('running {time}', time=clock(self.job.took()))} · {how}"
