"""The board (ctrl+b, ``/agents``; inline also ↓ from the input, the active-items row).

A picker docked at the input with a section per kind: creatures, sub-agents (running and
recently finished), jobs and approvals. Enter on a creature focuses it; on an approval it opens
the approval. Full screen shows a sub-agent or a job on the Work page; inline docks it at the
input: a trace that follows a running sub-agent live (``s`` stops it, ``e`` lists or groups its
calls, esc goes back to the input), a job's Stop / Background card.
"""

import shutil
from typing import TYPE_CHECKING, Any

from kohakutui.ui import Card, Node, Picker

import kohakuterrarium.terminal.ktui.frame.data as data
from kohakuterrarium.terminal.ktui.format import duration, one_line
from kohakuterrarium.terminal.ktui.frame.left import title_of, whose
from kohakuterrarium.terminal.ktui.guests import guest_of
from kohakuterrarium.terminal.ktui.pages.graph.picture import at_work, resting
from kohakuterrarium.terminal.ktui.view.calls.trace import (
    Trace,
    board_detail,
    board_label,
    trace_body,
    trace_view,
)
from kohakuterrarium.terminal.ktui.view.signs import ASKS
from kohakuterrarium.terminal.ktui.words import many, reason_of, say

if TYPE_CHECKING:
    from kohakuterrarium.terminal.ktui.shell.shell import Entry, KtuiShell


class Board:
    """Builds the board's items and acts on the chosen one."""

    def __init__(self, shell: "KtuiShell"):
        self.shell = shell

    async def open(self, section: str | None = None) -> None:
        """The board; ``section`` (a segment of the active row) opens on that section."""
        shell = self.shell
        match section:
            case "approvals":
                shell.interactions.open_current()
                return
            case "queued":
                shell.app.notify(
                    say("ctrl+x cancels the newest queued message"), "info"
                )
                return
        items = self.items()
        if not items:
            self.shell.app.notify(say("nothing running"), "info")
            return
        choice = await self.shell.panel(
            Picker(
                items=items,
                title=say("Creatures · jobs · approvals"),
                sidebar=True,
                max_visible=8,
                section=say(section) if section else None,
            )
        )
        if not choice:
            return

        kind, _, rest = str(choice).partition(":")
        match kind:
            case "trace" | "job" | "program" if shell.mode == "fullscreen":
                shell.chrome.choose(str(choice))
            case "creature":
                shell.focus(rest)
            case "left":
                await shell.gone.read(rest)
            case "ask":
                shell.interactions.open(shell.interactions.find(rest))
            case "trace":
                cid, _, job_id = rest.partition(":")
                await self.trace(cid, job_id)
            case "job":
                cid, _, job_id = rest.partition(":")
                await self.job(cid, job_id)
            case "program":
                await self.program(rest)

    def items(self) -> list[dict]:
        shell = self.shell
        items: list[dict] = []
        if shell.multi:
            for cid, entry in data.creatures(shell):
                view = entry.view
                running = shell.is_busy(entry)
                extra = say("{n} new", n=view.unread) if view.unread else ""
                what = shell.models.called(view.usage.model) or say("model ?")
                if guest_of(entry.creature) is not None:
                    running, what = False, say("outside KT")
                icon, _, state = resting(entry)
                if running:
                    icon, state = at_work(entry, say("running"))
                items.append(
                    {
                        "label": f"{icon} {view.name}",
                        "detail": " · ".join(p for p in (state, what, extra) if p),
                        "value": f"creature:{cid}",
                        "group": say("creatures"),
                        "current": cid == shell.focus_id,
                    }
                )
        items += [
            {
                "label": f"◯ {name}",
                "detail": say("read what it said"),
                "value": f"left:{name}",
                "group": say("left"),
            }
            for name in shell.gone.names()
        ]
        for cid, entry in shell.entries.items():
            # newest first; finished ones stay listed so their trace can still be read
            for trace in reversed(list(entry.view.traces.items.values())):
                items.append(
                    {
                        "label": board_label(trace),
                        "detail": board_detail(trace, entry.view.name),
                        "value": f"trace:{cid}:{trace.job_id}",
                        "group": say("sub-agents"),
                    }
                )
            for job in entry.view.jobs.values():
                if job.kind != "tool":
                    continue
                icon = "⏵" if job.background else "⚙"
                items.append(
                    {
                        "label": f"{icon} {job.name}  {one_line(job.detail, 50)}",
                        "detail": f"{entry.view.name} · {job.where} · {duration(job.so_far())}",
                        "value": f"job:{cid}:{job.job_id}",
                        "group": say("jobs"),
                    }
                )
        shell.left_running.poll()
        items += [
            {
                "label": f"⏵ {title_of(row)}",
                "detail": f"{whose(row)} · {say('its command has ended')}",
                "value": f"program:{row['id']}",
                "group": say("jobs"),
            }
            for row in shell.left_running.rows
        ]
        for pending in shell.interactions.items:
            items.append(
                {
                    "label": f"{ASKS} {pending.title}",
                    "detail": say("{name} · waiting for you", name=pending.view.name),
                    "value": f"ask:{pending.id}",
                    "group": say("approvals"),
                }
            )
        return items

    def segments(self) -> list[dict]:
        """The active-items row under the input, one segment per kind; empty hides it."""
        shell = self.shell
        segments = []
        # creatures are not a segment: the full-screen rail and /focus or @name cover them
        jobs = [j for e in shell.entries.values() for j in e.view.jobs.values()]
        agents = sum(1 for j in jobs if j.kind == "subagent")
        background = sum(1 for j in jobs if j.background and j.kind == "tool")
        shell.left_running.poll()
        background += len(shell.left_running.rows)
        if agents:
            segments.append(
                {
                    "label": f"◆ {many(agents, '{n} sub-agent', '{n} sub-agents')}",
                    "value": "sub-agents",
                }
            )
        if background:
            segments.append(
                {
                    "label": "⏵ "
                    + many(background, "{n} background task", "{n} background tasks"),
                    "value": "jobs",
                }
            )
        queued = shell.focused.view.queued_count
        if queued:
            segments.append(
                {"label": say("⋯ {queued} queued", queued=queued), "value": "queued"}
            )
        waiting, elsewhere = shell.interactions.count, shell.elsewhere
        if shell.interactions.one_in_sight:
            waiting = 0
        waiting += elsewhere.here
        label = say("? {count} waiting · F2", count=waiting) if waiting else ""
        if elsewhere.count:
            more = elsewhere.label()
            label = f"{label} · {more}" if label else f"{ASKS} {more}"
            if shell.interactions.current is None and not waiting:
                label += " · F2"
        if label:
            segments.append({"label": label, "value": "approvals"})
        return segments

    async def job(self, cid: str, job_id: str) -> None:
        shell = self.shell
        entry = shell.entries.get(cid)
        job = entry.view.jobs.get(job_id) if entry else None
        if entry is None or job is None:
            shell.app.notify(say("that job already finished"), "info")
            return
        actions = [{"id": "stop", "label": say("Stop")}]
        holder = job.holder
        if holder:
            actions.insert(0, {"id": "holder", "label": say("Stop what it waits for")})
        if not (job.background or job.by_user):
            actions.append({"id": "background", "label": say("Move to background")})
        actions.append({"id": "back", "label": say("Back")})
        runs = say("running {time}", time=duration(job.so_far()))
        body = f"`{job.detail}`\n\n{entry.view.name} · {runs}"
        if holder:
            body += f"\n\n{job.where}"
        choice = await shell.panel(Card(title=job.name, body=body, actions=actions))
        match choice:
            case "holder":
                entry.agent._cancel_job(holder, entry.view.job_name(holder))
            case "stop":
                stop_job(entry, job_id, job.name)
            case "background":
                if not entry.agent._promote_handle(job_id):
                    shell.app.notify(
                        say("this job cannot move to the background"), "warning"
                    )

    async def program(self, left_id: str) -> None:
        """What a command left running: whose it is, and ending it."""
        shell = self.shell
        row = shell.left_running.find(left_id)
        if row is None:
            shell.app.notify(say("that job already finished"), "info")
            return
        body = f"`{title_of(row)}`\n\n{whose(row)} · {say('its command has ended')}"
        actions = [
            {"id": "stop", "label": say("Stop")},
            {"id": "back", "label": say("Back")},
        ]
        card = Card(title=row["tool"], body=body, actions=actions)
        if await shell.panel(card) != "stop":
            return
        try:
            await shell.left_running.end(left_id)
        except Exception as exc:  # noqa: BLE001 - said to the user
            shell.app.notify(one_line(reason_of(exc), 300), "error")

    async def trace(self, cid: str, job_id: str) -> None:
        """A sub-agent's trace, docked at the input; follows it while it runs."""
        shell = self.shell
        entry = shell.entries.get(cid)
        trace = entry.view.traces.get(job_id) if entry else None
        if entry is None or trace is None:
            shell.app.notify(say("that sub-agent is no longer listed"), "info")
            return
        grouped = True
        while True:
            choice = await self._show_trace(entry, trace, grouped)
            match choice:
                case answer if answer == say("stop") and trace.running:
                    entry.agent._cancel_job(job_id, trace.name)
                    shell.app.notify(say("stopping {name}", name=trace.name), "info")
                case answer if answer in (say("list calls"), say("group calls")):
                    grouped = not grouped
                case _:
                    return

    async def _show_trace(self, entry: Any, trace: Trace, grouped: bool) -> Any:
        batch = entry.view.batch_size
        height = trace_height()
        state: dict[str, Node] = {}

        def opened(node: Node) -> None:
            state["box"] = node
            state["body"] = node.add(trace_body(trace, batch if grouped else 0))

        def changed(t: Trace) -> None:
            box = state.get("box")
            if t is not trace or box is None:
                return
            state["body"].remove()
            state["body"] = box.add(trace_body(trace, batch if grouped else 0))
            # the stop key goes away once it finished
            if not trace.running:
                box.update(
                    keys={"e": (say("list calls") if grouped else say("group calls"))}
                )

        spec = trace_view(trace, entry.view.name, height, batch, grouped)
        spec.children = []
        stop = entry.view.traces.listen(changed)
        try:
            return await self.shell.panel(spec, on_open=opened)
        finally:
            stop()


def stop_job(entry: "Entry", job_id: str, name: str) -> None:
    """Stops a call or sub-agent of the creature, or a ``!`` command of the user."""
    job = entry.view.jobs.get(job_id)
    if job is not None and job.by_user:
        job.by_user.stop()
    else:
        entry.agent._cancel_job(job_id, name)


def trace_height() -> int:
    """Rows of trace shown at once: most of the screen, leaving the transcript tail visible."""
    rows = shutil.get_terminal_size((100, 30)).lines
    return max(6, min(40, rows * 2 // 3 - 4))
