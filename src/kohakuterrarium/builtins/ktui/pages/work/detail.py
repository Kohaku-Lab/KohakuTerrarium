"""What the Work page shows on the right: a document of its own per entry, kept up to date
while it is shown.
"""

import time
from datetime import datetime
from typing import TYPE_CHECKING, Any

from kohakutui.ui import Cell, Code, Markdown, Node, Stack, Text

from kohakuterrarium.builtins.ktui.format import clock
from kohakuterrarium.builtins.ktui.pages.sections import Section, Sections
from kohakuterrarium.builtins.ktui.tool_bodies import image_cell, media_cell
from kohakuterrarium.builtins.ktui.trace import Trace, step_props

if TYPE_CHECKING:
    from kohakuterrarium.builtins.ktui.pending import Pending
    from kohakuterrarium.builtins.ktui.shell import KtuiShell


class Detail:
    """The base: a document and the line of facts under it."""

    # opens at its newest line and follows it
    follows = False

    def __init__(self, shell: "KtuiShell"):
        self.shell = shell
        self.doc: Node = shell.app.add_document()

    def refresh(self) -> None:
        """Once a second and after every change of the session."""

    def facts(self) -> str:
        return ""

    def close(self) -> None:
        """Nothing is read for it any more (its document goes with the frame)."""


class Gone(Detail):
    def __init__(self, shell: "KtuiShell", text: str = "no longer listed"):
        super().__init__(shell)
        self.doc.add(Text(text, tone="muted"))


class Question(Detail):
    """An approval or a question with everything it says."""

    def __init__(self, shell: "KtuiShell", pending: "Pending"):
        super().__init__(shell)
        self.pending = pending
        self.doc.add(Text(pending.question, bold=True, tone="attention"))
        about = pending.about
        if about:
            card = pending.event.type == "card"
            self.doc.add(Markdown(source=about) if card else Code(value=about))
        labels = [str(o.get("label") or o.get("id")) for o in pending.options()]
        if labels:
            self.doc.add(Text("answers: " + " · ".join(labels), tone="muted"))

    def facts(self) -> str:
        waited = clock(time.monotonic() - self.pending.created)
        name = self.pending.view.name
        parts = [f"waiting {waited}", name] if name else [f"waiting {waited}"]
        return " · ".join(parts) + self.pending.deadline()


class Media(Detail):
    """A picture, or the file of a video or a sound to open elsewhere."""

    def __init__(self, shell: "KtuiShell", art: tuple[str, str, str], place: Any):
        super().__init__(shell)
        kind, url, name = art
        width = shell.size[0] - shell.chrome.pages.beside(shell.size[0]) - 6
        self.doc.add(
            image_cell(url, name, width=max(20, min(width, 96)), place=place)
            if kind == "image"
            else media_cell(url, name, kind, place)
        )


class TraceDetail(Detail):
    """A sub-agent: its task, its calls as they come, what it returned."""

    follows = True

    def __init__(self, shell: "KtuiShell", trace: Trace, creature: str, traces: Any):
        super().__init__(shell)
        self.trace, self.creature = trace, creature
        task = Markdown(source=trace.task or "(no task text)")
        self.doc.add(Cell(role="user", title="task", tone="agent", children=[task]))
        self._calls = self.doc.add(Stack())
        self._drawn: list[tuple[Node, dict]] = []
        self._result: Node | None = None
        self._stop = traces.listen(self._changed)
        self._changed(trace)

    def _changed(self, trace: Trace) -> None:
        if trace is not self.trace:
            return
        for i, step in enumerate(trace.steps):
            props = step_props(step)
            if i == len(self._drawn):
                self._drawn.append((self._calls.add(Cell(role="tool", **props)), props))
            elif self._drawn[i][1] != props:
                self._drawn[i] = (self._drawn[i][0].update(**props), props)
        if not trace.running and self._result is None:
            self._result = self.doc.add(_result(trace))

    def facts(self) -> str:
        trace = self.trace
        plural = "" if len(trace.steps) == 1 else "s"
        state = "running" if trace.running else FINAL.get(trace.status, trace.status)
        where = "background" if trace.background else "foreground"
        return (
            f"{state} {clock(trace.took())} · {self.creature} · sub-agent"
            + (f" · {where}" if trace.running else "")
            + f" · {len(trace.steps)} call{plural}"
        )

    def close(self) -> None:
        self._stop()


FINAL = {"ok": "finished", "error": "failed", "interrupted": "stopped"}


def _result(trace: Trace) -> Cell:
    if trace.error:
        return Cell(role="error", children=[Text(trace.error)])
    text = trace.result or "(it returned nothing)"
    return Cell(role="assistant", children=[Markdown(source=text)])


class Figures(Detail):
    """Titled lists of facts, asked for again on every refresh."""

    def __init__(self, shell: "KtuiShell", read: Any):
        super().__init__(shell)
        self._read = read
        self._sections = Sections(self.doc, spaced=False)
        self.refresh()

    def refresh(self) -> None:
        found: list[Section] = self._read()
        self._sections.show(found)


def when(at: datetime) -> str:
    """In the user's own time zone."""
    return at.astimezone().strftime("%m-%d %H:%M")
