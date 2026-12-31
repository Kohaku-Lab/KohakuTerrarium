"""What the Work page shows on the right: a document of its own per entry, kept up to date
while it is shown.
"""

import time
from datetime import datetime
from typing import TYPE_CHECKING, Any

from kohakutui.ui import Cell, Code, Markdown, Node, Stack, Text

from kohakuterrarium.terminal.ktui.asked.card import (
    answers,
    remark_lines,
    said_lines,
    since_asked,
    whole,
)
from kohakuterrarium.terminal.ktui.asked.interactions import away_at, machine_of
from kohakuterrarium.terminal.ktui.asked.pending import declining_first
from kohakuterrarium.terminal.ktui.format import age, clock
from kohakuterrarium.terminal.ktui.frame.left import whose
from kohakuterrarium.terminal.ktui.history.spent import used
from kohakuterrarium.terminal.ktui.view.calls.call_ends import plain_end
from kohakuterrarium.terminal.ktui.view.calls.change import drawn
from kohakuterrarium.terminal.ktui.view.calls.tool_bodies import image_cell, media_cell
from kohakuterrarium.terminal.ktui.view.calls.trace import Trace, step_props
from kohakuterrarium.terminal.ktui.words import many, say

if TYPE_CHECKING:
    from kohakuterrarium.terminal.ktui.asked.elsewhere import Asked
    from kohakuterrarium.terminal.ktui.asked.pending import Pending
    from kohakuterrarium.terminal.ktui.shell.shell import KtuiShell
    from kohakuterrarium.terminal.ktui.view.view import CreatureView


class Detail:
    """The base: a document and the line of facts under it."""

    # opens at its newest line and follows it
    follows = False

    def __init__(self, shell: "KtuiShell"):
        self.shell = shell
        self.doc: Node = shell.app.add_document()
        # what begins with what it is about
        self.told: Node = self.doc

    def refresh(self) -> None:
        """Once a second and after every change of the session."""

    def facts(self) -> str:
        return ""

    def close(self) -> None:
        """Nothing is read for it any more (its document goes with the frame)."""


class Gone(Detail):
    def __init__(self, shell: "KtuiShell", text: str = say("no longer listed")):
        super().__init__(shell)
        self.doc.add(Text(say(text), tone="muted"))


class Program(Detail):
    """What a command left running, with the whole command."""

    def __init__(self, shell: "KtuiShell", row: dict[str, Any]):
        super().__init__(shell)
        self._row = row
        self.doc.add(Code(value=row["command"]))
        self.doc.add(Text(say("its command has ended"), tone="muted"))
        goes_on = say("It goes on until it ends by itself or you stop it.")
        self._goes_on = self.doc.add(Text(goes_on))

    @property
    def _ended(self) -> bool:
        return self.shell.left_running.find(self._row["id"]) is None

    def refresh(self) -> None:
        if self._ended:
            self._goes_on.update(value=say("finished"))

    def facts(self) -> str:
        return self._row["creature"] if self._ended else whose(self._row)


class FarQuestion(Detail):
    """What waits in another session: answering it goes there, or is done here. Also what a
    restart cut off, which goes on from here."""

    def __init__(self, shell: "KtuiShell", there: "Asked"):
        super().__init__(shell)
        self._there = there
        self.doc.add(Text(there.text or there.creature, bold=True, tone="attention"))
        said = say("asked in {session} · answering goes there", session=there.session)
        if there.cut_off:
            said = f"{there.session} · {there.creature}"
        elif there.is_made:
            said = f"{say('{name} is made in Studio', name=there.who)} · {there.then}"
        self.doc.add(Text(said, tone="muted"))

    def facts(self) -> str:
        return self._there.speaker


class Question(Detail):
    """An approval or a question with everything it says."""

    def __init__(self, shell: "KtuiShell", pending: "Pending"):
        super().__init__(shell)
        self.pending = pending
        # How many remarks of managers it shows; None until all else is there.
        self._said: int | None = None
        self._remarks: Node | None = None
        self.doc.add(Text(pending.question, bold=True, tone="attention"))
        change, about = pending.change(), pending.about
        if pending.spec is not None:
            shell.spawn(self._fill(pending.spec))
            return
        if change is not None:
            self.told = self.doc.add(drawn(change))
        elif about:
            card = pending.event.type == "card"
            said = Markdown(source=about) if card else Code(value=about)
            self.told = self.doc.add(said)
        options = declining_first(pending.options())
        labels = [str(o.get("label") or o.get("id")) for o in options]
        if labels:
            self._name_answers(labels)

    def _name_answers(self, labels: list[str]) -> None:
        said = say("answers: {answers}", answers=" · ".join(labels))
        self.doc.add(Text(said, tone="muted"))

    def refresh(self) -> None:
        if self._said is None:
            return
        remarks = "\n".join(remark_lines(self.pending.remarks))
        if remarks and self._remarks is None:
            self._remarks = self.doc.add(Text(remarks, tone="accent"), index=1)
        elif self._remarks is not None:
            self._remarks.update(value=remarks, hidden=not remarks)
        for line in said_lines(self.pending.spec or {}, self._said):
            self.doc.add(Text(line))
            self._said += 1

    def facts(self) -> str:
        pending = self.pending
        passed = time.monotonic() - pending.created
        name = " · ".join(filter(None, (pending.view.name, machine_of(pending))))
        if not pending.waits:
            said = say("asked {when}", when=age(passed))
        elif passed < 86400:
            said = say("waiting {waited}", waited=clock(passed))
        else:
            said = age(passed)
        parts = [said] + ([name] if name else [])
        if machine := away_at(pending):
            parts.append(
                say("{machine} gets the answer once it is back", machine=machine)
            )
        if not pending.waits:
            parts.append(say("it goes on without the answer"))
        if spec := pending.spec:
            if (number := int(spec.get("number") or 1)) > 1:
                parts.append(say("version {n}", n=number))
        if count := len(pending.remarks):
            kept = "{n} remark, sent with your answer"
            parts.append(many(count, kept, "{n} remarks, sent with your answer"))
        if until := self.pending.deadline():
            parts.append(say("answer by {until}", until=until))
        return " · ".join(parts)

    async def _fill(self, spec: dict[str, Any]) -> None:
        pending = self.pending
        now = await since_asked(pending.id, pending.view, self.shell)
        parts = await whole(spec, pending.view, self.shell, pending.former)
        with self.shell.app.batch():
            for part in ([] if now is None else [now]) + parts:
                self.doc.add(part)
            self._said = 0
            self.refresh()
            labels = [label for _, label in answers(spec, clipped=False)]
            self._name_answers(labels)
        if self.shell.chrome.reads(f"ask:{self.pending.id}"):
            self.shell.app.scroll_to(top=True)


class Media(Detail):
    """A picture, or the file of a video or a sound to open elsewhere."""

    def __init__(self, shell: "KtuiShell", art: tuple[str, str, str], place: Any):
        super().__init__(shell)
        kind, url, name = art
        width = shell.chrome.columns() - 6
        self.doc.add(
            image_cell(url, name, width=max(20, min(width, 96)), place=place)
            if kind == "image"
            else media_cell(url, name, kind, place)
        )


class TraceDetail(Detail):
    """A sub-agent: its task, its calls as they come, what it returned."""

    follows = True

    def __init__(self, shell: "KtuiShell", trace: Trace, view: "CreatureView"):
        super().__init__(shell)
        self.trace, self.view = trace, view
        task = Markdown(source=trace.task or say("(no task text)"))
        self.doc.add(
            Cell(role="user", title=say("task"), tone="agent", children=[task])
        )
        self._calls = self.doc.add(Stack())
        self._drawn: list[tuple[Node, dict]] = []
        self._result: Node | None = None
        self._stop = view.traces.listen(self._changed)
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
        final = FINAL.get(trace.status, trace.status)
        state = say("running" if trace.running else final)
        where = say("background" if trace.background else "foreground")
        calls = many(len(trace.steps), "{n} call", "{n} calls")
        spent = used(self.view.usage.children.get(trace.job_id, {}))
        return (
            f"{state} {clock(trace.took())} · {self.view.name} · {say('sub-agent')}"
            + (f" · {where}" if trace.running else "")
            + f" · {calls}"
            + (f" · {spent}" if spent else "")
        )

    def close(self) -> None:
        self._stop()


FINAL = {
    "ok": "finished",
    "error": "failed",
    "interrupted": "stopped",
    "not_started": "not started",
}


def _result(trace: Trace) -> Cell:
    if plain := plain_end(trace.error):
        return Cell(role="assistant", children=[Text(plain, tone="muted")])
    if trace.error:
        return Cell(role="error", children=[Text(trace.error)])
    text = trace.result or say("(it returned nothing)")
    return Cell(role="assistant", children=[Markdown(source=text)])


def when(at: datetime) -> str:
    """In the user's own time zone."""
    return at.astimezone().strftime("%m-%d %H:%M")
