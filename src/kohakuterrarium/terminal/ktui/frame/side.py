"""The third column of a wide terminal: the work that runs, each with its last calls. It keeps
its width when nothing does. enter or a click shows the work on the Work page.
"""

from typing import TYPE_CHECKING

from kohakutui.ui import Node, Pane, Text, Tree

from kohakuterrarium.terminal.ktui.format import clock, one_line
from kohakuterrarium.terminal.ktui.frame.look import FRAME
from kohakuterrarium.terminal.ktui.frame.widths import MIN_WIDTH, SIDE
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
        self.pane: Node | None = None
        self.tree: Node | None = None
        self._nothing: Node | None = None
        self._drawn: list[dict] | None = None

    def build(self) -> None:
        spec = Pane(
            side="right", min=MIN_WIDTH[SIDE], title=say("Running"), hidden=True
        )
        spec.background = FRAME
        self.pane = self.shell.app.panels.add(spec)
        self._nothing = self.pane.add(Text(say(NOTHING), tone="faint"))
        self.tree = self.pane.add(Tree(items=[]))
        self.refresh()

    def lay_out(self, column: dict | None) -> None:
        """Its width and whether it is folded; none while it is not shown."""
        if column is not None:
            self.pane.update(hidden=False, **column)
        else:
            self.pane.update(hidden=True)

    def relabel(self) -> None:
        """The language of the user changed."""
        self.pane.update(title=say("Running"))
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
        return [self._item(cid, entry, job) for _, cid, entry, job in found]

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
