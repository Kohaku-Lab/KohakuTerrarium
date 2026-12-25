"""A tool call's output on the Work page, read on once a second while it runs."""

import asyncio
from typing import TYPE_CHECKING, Any

from kohakutui.ui import Code, Component, Log, Node, Text

from kohakuterrarium.builtins.plugins.permgate.arguments import shown_args
from kohakuterrarium.core.jobs.output import LINES
from kohakuterrarium.terminal.ktui.format import clock
from kohakuterrarium.terminal.ktui.pages.work.detail import FINAL, Detail
from kohakuterrarium.terminal.ktui.plain import Plain
from kohakuterrarium.terminal.ktui.questions import argument_name
from kohakuterrarium.terminal.ktui.view.calls.call_ends import plain_end
from kohakuterrarium.terminal.ktui.view.calls.change import change_lines, drawn
from kohakuterrarium.terminal.ktui.view.commands import LEFT_OUT
from kohakuterrarium.terminal.ktui.words import say
from kohakuterrarium.terrarium.service.service import LocalTerrariumService

if TYPE_CHECKING:
    from kohakuterrarium.terminal.ktui.shell.shell import KtuiShell
    from kohakuterrarium.terminal.ktui.view.state import Job

EVERY = 1.0
AT_THE_END = "output appears when it ends"
NOT_KEPT = "the rest of its output is not kept any more"


async def read_output(engine: Any, cid: str, job_id: str, after: int | None) -> Any:
    """``TerrariumService.job_output`` of this process or of the server ktui is attached to."""
    remote = getattr(engine, "remote_job_output", None)
    if remote is not None:
        return await remote(cid, job_id, after)
    return await LocalTerrariumService(engine).job_output(cid, job_id, after)


class JobDetail(Detail):
    """The command, then what it writes."""

    def __init__(self, shell: "KtuiShell", job: "Job", creature: str, cid: str):
        super().__init__(shell)
        self.job, self.creature, self.cid = job, creature, cid
        # what a command wrote last says how it went; anything else is read from its start
        self.follows = job.ended is None or _command(job) is not None
        for part in _asked_for(job):
            self.doc.add(part)
        self._note: Node | None = None
        self._said = ""
        self._log: Node | None = None
        self._plain = Plain()
        self._cursor: int | None = None
        self._task = asyncio.create_task(self._follow())

    def close(self) -> None:
        self._task.cancel()

    def facts(self) -> str:
        job = self.job
        if job.ended is not None:
            state = say(FINAL.get(job.status, job.status))
            return f"{state} {clock(job.took())} · {self.creature} · {job.name}"
        runs = say("running {time}", time=clock(job.took()))
        return f"{runs} · {self.creature} · {job.name} · {job.where}"

    async def _follow(self) -> None:
        while True:
            if self.job.away:
                self._say(say("{machine} is away", machine=self.job.away), "muted")
                await asyncio.sleep(EVERY)
                continue
            try:
                found = await self._read()
            except Exception as exc:
                self._say(say("output not read: {why}", why=exc), "error")
            else:
                self._show(found)
                if found is None or not found["running"]:
                    return
            await asyncio.sleep(EVERY)

    async def _read(self) -> Any:
        if self.job.by_user is not None:
            return self.job.by_user.output(self._cursor)
        return await read_output(
            self.shell.engine, self.cid, self.job.job_id, self._cursor
        )

    def _show(self, found: dict | None) -> None:
        if found is None:
            self._write(self.job.output)
            self._say(say(NOT_KEPT), "muted")
            return
        gap = found["start"] > (self._cursor or 0)
        self._cursor = found["cursor"]
        line = f"{say(LEFT_OUT)}\n" if gap else ""
        ended = "" if found["running"] or self._log else plain_end(found["text"])
        if ended:
            self._say(ended, "muted")
            return
        self._write(("\n" if gap and self._log else "") + line + found["text"])
        if found["running"]:
            self._say("" if found["live"] or self._log else say(AT_THE_END), "muted")
        elif found["error"]:
            ended = plain_end(str(found["error"]))
            self._say(ended or str(found["error"]), "muted" if ended else "error")
        else:
            self._say("" if self._log else say("no output"), "muted")

    def _write(self, text: str) -> None:
        text = self._plain(text)
        if text:
            if self._log is None:
                self._say("", "muted")
                self._log = self.doc.add(Log(max_lines=LINES, height=LINES))
            self._log.append(text)

    def _say(self, text: str, tone: str) -> None:
        """The line after the output; empty: none."""
        if text == self._said:
            return
        self._said = text
        if self._note is not None:
            self._note.remove()
            self._note = None
        if text:
            self._note = self.doc.add(Text(text, tone=tone))


def _command(job: "Job") -> str | None:
    """What a shell call runs."""
    command = job.args.get("command") if isinstance(job.args, dict) else None
    return command if isinstance(command, str) else None


def _asked_for(job: "Job") -> list[Component]:
    """What the call was asked to do: the change of a file, else :func:`command_text`."""
    if isinstance(job.args, dict):
        change = change_lines(job.name, shown_args(job.args))
        if change is not None:
            return [Text(job.name, tone="muted"), drawn(change)]
    return [Code(value=command_text(job))]


def command_text(job: "Job") -> str:
    """The whole command of a shell call, else every argument on a line of its own."""
    if (command := _command(job)) is not None:
        return command
    args = job.args if isinstance(job.args, dict) else {}
    lines = [
        f"{argument_name(k)}: {v}"
        for k, v in args.items()
        if not str(k).startswith("_")
    ]
    return "\n".join([job.name, *lines] if lines else [f"{job.name}  {job.detail}"])
