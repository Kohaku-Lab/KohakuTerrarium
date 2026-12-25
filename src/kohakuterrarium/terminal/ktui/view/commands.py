"""The cells of the user's own ``!`` commands, mixed into ``CreatureView``. Each stands apart
from the creature's calls, shows its output as it comes, and says how to stop it."""

from dataclasses import dataclass
from typing import Any

from kohakutui.ui import Cell, Log, Node, Text

from kohakuterrarium.terminal.ktui.format import duration, one_line
from kohakuterrarium.terminal.ktui.view.calls.runs import (
    OUTPUT_LINES,
    PREVIEW_LINES,
    output_box,
)
from kohakuterrarium.terminal.ktui.view.calls.tool_bodies import tool_summary
from kohakuterrarium.terminal.ktui.view.state import Job
from kohakuterrarium.terminal.ktui.words import say

LEFT_OUT = "… output left out …"


@dataclass
class _Command:
    cell: Node
    # that older output is not shown
    left_out: Node
    # that it runs, and what stops it
    about: Node
    said: str = ""
    log: Node | None = None
    lines: int = 0


class CommandCells:
    app: Any
    doc: Any
    jobs: dict[str, Job]

    def _init_commands(self) -> None:
        self._commands: dict[str, _Command] = {}

    def _command_start(self, job_id: str, line: str) -> None:
        self._assistant_end()
        said = one_line(line, self.room("!"))
        cell = self.doc.add(
            Cell(role="tool", title="!", detail=said, status="running", tone="tool")
        )
        left_out = cell.add(Text(say(LEFT_OUT), tone="faint"))
        left_out.update(hidden=True)
        about = cell.add(Text("", tone="faint"))
        self._commands[job_id] = _Command(cell, left_out, about)

    def _command_on(self, job_id: str, machine: str) -> None:
        """It runs on another computer."""
        if (shown := self._commands.get(job_id)) is not None:
            shown.cell.update(title=f"! {machine}")

    def _command_output(self, job_id: str, text: str, gap: bool, about: str) -> None:
        """More output; ``gap``: what came right before it is not known."""
        shown = self._commands.get(job_id)
        if shown is None:
            return
        with self.app.batch():
            if gap and shown.log is not None:
                shown.log.remove()
                shown.log, shown.lines = None, 0
            if text:
                if shown.log is None:
                    log = Log(max_lines=OUTPUT_LINES, height=PREVIEW_LINES)
                    shown.log = shown.cell.add(log, index=1)
                shown.log.append(text)
                shown.lines += text.count("\n")
            if gap or shown.lines > OUTPUT_LINES:
                shown.left_out.update(hidden=False)
            if about != shown.said:
                shown.said = about
                shown.about.update(value=about)

    def _command_end(self, job: Job, status: str, error: str, output: str) -> None:
        """It is over; ``error``: what there is to say about its end."""
        shown = self._commands.pop(job.job_id, None)
        stopped = say("cancelled by user") if status == "interrupted" else ""
        why = " · ".join(part for part in (stopped, error) if part)
        about = {
            "status": status,
            "summary": why or tool_summary("!", None, output, limit=self.room()),
            "trailer": duration(job.took()),
        }
        said = Text(why, tone="danger" if status == "error" else "muted")
        if shown is None:
            inside = [output_box(output)] if output.strip() else []
            inside += [said] if why else []
            detail = job.detail
            self._seal_late(
                Cell(role="tool", title="!", detail=detail, children=inside, **about)
            )
            return
        with self.app.batch():
            shown.about.remove()
            if shown.lines > PREVIEW_LINES:
                # in this box the lines before the last ones can be scrolled to
                shown.log.remove()
                shown.cell.add(output_box(output))
            if why:
                shown.cell.add(said)
            shown.cell.update(**about)
            shown.cell.seal()

    def _commands_to_background(self) -> None:
        """Closes the cells of what still runs: inline an open one would keep all that
        follows out of scrollback. The end is told in a cell of its own."""
        for job_id, shown in self._commands.items():
            shown.about.remove()
            summary = say("moved to the background (ctrl+b)")
            shown.cell.update(status=say("background"), summary=summary)
            shown.cell.seal()
            if job_id in self.jobs:
                self.jobs[job_id].background = True
        self._commands.clear()
