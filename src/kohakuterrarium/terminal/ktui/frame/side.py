"""The third column of a wide terminal: the work that runs, each with its last calls, and what commands left running. It keeps
its width when nothing does. enter or a click shows the work on the Work page.
"""

from typing import TYPE_CHECKING

from kohakutui.ui import Node, Text, Tree

from kohakuterrarium.terminal.ktui.format import clock, one_line
from kohakuterrarium.terminal.ktui.frame.areas import SIDE
from kohakuterrarium.terminal.ktui.frame.left import title_of, whose
from kohakuterrarium.terminal.ktui.frame.look import FRAME
from kohakuterrarium.terminal.ktui.view.calls.trace import STATUS_ICON, Step, Trace
from kohakuterrarium.terminal.ktui.words import say

if TYPE_CHECKING:
    from kohakuterrarium.terminal.ktui.shell.shell import Entry, KtuiShell
    from kohakuterrarium.terminal.ktui.view.state import Job

NOTHING = "no tool or sub-agent is running"
# the newest calls of a sub-agent
CALLS = 8


class Side:
    """The Chat page's right panel."""

    def __init__(self, shell: "KtuiShell"):
        self.shell = shell
        self.tree: Node | None = None
        self._nothing: Node | None = None
        self._drawn: list[dict] | None = None

    def build(self) -> None:
        column = self.shell.app.area(SIDE).update(background=FRAME)
        self._nothing = column.add(Text(say(NOTHING), tone="faint"))
        self.tree = column.add(Tree(items=[]))
        self.refresh()

    def relabel(self) -> None:
        """The language of the user changed."""
        self._nothing.update(value=say(NOTHING))

    def owns(self, node_id: int) -> bool:
        return self.tree is not None and self.tree.id == node_id

    def refresh(self) -> None:
        items = self._items()
        if items == self._drawn:
            return
        self._drawn = items
        self._nothing.update(hidden=bool(items))
        self.tree.update(items=items, hidden=not items)

    def _items(self) -> list[dict]:
        """The oldest first, so what is read stays where it is."""
        found = [
            (job.started, cid, entry, job)
            for cid, entry in self.shell.entries.items()
            for job in entry.view.jobs.values()
        ]
        found.sort(key=lambda f: f[0])
        items = [self._item(cid, entry, job) for _, cid, entry, job in found]
        return items + [_program(row) for row in self.shell.left_running.rows]

    def _item(self, cid: str, entry: "Entry", job: "Job") -> dict:
        trace = entry.view.traces.get(job.job_id) if job.kind == "subagent" else None
        kind = "job" if job.kind == "tool" else "trace"
        value = f"{kind}:{cid}:{job.job_id}"
        about = [clock(job.so_far()), entry.view.name]
        about.append(job.where)
        inside = [{"label": " · ".join(about), "value": value, "tone": "muted"}]
        inside += [_call(step, value) for step in _last(trace)]
        return {
            "label": job.name,
            "detail": one_line(job.detail, 160),
            "icon": "⚙" if kind == "job" else "◆",
            "tone": "running",
            "value": value,
            "open": True,
            "children": inside,
        }


def _program(row: dict) -> dict:
    """What an ended command left running."""
    value = f"program:{row['id']}"
    return {
        "label": title_of(row),
        "icon": "⏵",
        "tone": "running",
        "value": value,
        "open": True,
        "children": [{"label": whose(row), "value": value, "tone": "muted"}],
    }


def _last(trace: Trace | None) -> list[Step]:
    return trace.steps[-CALLS:] if trace is not None else []


def _call(step: Step, value: str) -> dict:
    about = " · ".join(p for p in (step.detail, step.summary) if p)
    return {
        "label": step.tool,
        "detail": one_line(about, 120) or None,
        "icon": STATUS_ICON.get(step.status, "·"),
        "value": value,
    }
