"""A tool call's output on the Work page, read on once a second while it runs."""

import asyncio
import re
from typing import TYPE_CHECKING, Any

from kohakutui.ui import Code, Log, Node, Text

from kohakuterrarium.builtins.ktui.format import clock
from kohakuterrarium.builtins.ktui.pages.work.detail import FINAL, Detail
from kohakuterrarium.builtins.ktui.words import say
from kohakuterrarium.core.jobs.output import LINES
from kohakuterrarium.terrarium.service.service import LocalTerrariumService

if TYPE_CHECKING:
    from kohakuterrarium.builtins.ktui.shell import KtuiShell
    from kohakuterrarium.builtins.ktui.view_state import Job

EVERY = 1.0
AT_THE_END = "output appears when it ends"
NOT_KEPT = "the rest of its output is not kept any more"
LEFT_OUT = "… output left out …"
# colours, cursor moves, titles and links
ESCAPES = re.compile(
    r"\x1b(?:\[[0-?]*[ -/]*[@-~]|\][^\x07\x1b]*(?:\x07|\x1b\\)|[@-Z\\^_=>])"
)
# one that the end of the text cuts
OPEN_ESCAPE = re.compile(r"\x1b(?:\[[0-?]*[ -/]*|\][^\x07\x1b]*\x1b?)?$")


class Plain:
    """Terminal output as text, in pieces: an escape sequence may span two of them."""

    def __init__(self) -> None:
        self._held = ""

    def __call__(self, text: str) -> str:
        text = ESCAPES.sub("", self._held + text).replace("\r\n", "\n")
        cut = OPEN_ESCAPE.search(text)
        end = cut.start() if cut else len(text) - text.endswith("\r")
        self._held = text[end:]
        return text[:end]


async def read_output(engine: Any, cid: str, job_id: str, after: int | None) -> Any:
    """``TerrariumService.job_output`` of this process or of the server ktui is attached to."""
    remote = getattr(engine, "remote_job_output", None)
    if remote is not None:
        return await remote(cid, job_id, after)
    return await LocalTerrariumService(engine).job_output(cid, job_id, after)


class JobDetail(Detail):
    """The command, then what it writes."""

    follows = True

    def __init__(self, shell: "KtuiShell", job: "Job", creature: str, cid: str):
        super().__init__(shell)
        self.job, self.creature, self.cid = job, creature, cid
        self.doc.add(Code(value=command_text(job)))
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
            try:
                found = await read_output(
                    self.shell.engine, self.cid, self.job.job_id, self._cursor
                )
            except Exception as exc:
                self._say(say("output not read: {why}", why=exc), "error")
            else:
                self._show(found)
                if found is None or not found["running"]:
                    return
            await asyncio.sleep(EVERY)

    def _show(self, found: dict | None) -> None:
        if found is None:
            self._write(self.job.output)
            self._say(say(NOT_KEPT), "muted")
            return
        gap = self._cursor is not None and found["start"] > self._cursor
        self._cursor = found["cursor"]
        self._write((f"\n{say(LEFT_OUT)}\n" if gap else "") + found["text"])
        if found["running"]:
            self._say("" if found["live"] or self._log else say(AT_THE_END), "muted")
        elif found["error"]:
            self._say(str(found["error"]), "error")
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


def command_text(job: "Job") -> str:
    """The whole command of a shell call, else every argument on a line of its own."""
    args = job.args if isinstance(job.args, dict) else {}
    if isinstance(args.get("command"), str):
        return args["command"]
    lines = [f"{k}: {v}" for k, v in args.items() if not str(k).startswith("_")]
    return "\n".join([job.name, *lines] if lines else [f"{job.name}  {job.detail}"])
