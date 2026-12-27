"""What the pages and the palette list, read from the shell: running tools, sub-agents, the
graph and drives. Plain data (tree items, rows)."""

import asyncio
import time
from typing import TYPE_CHECKING, Any

from kohakuterrarium.terminal.ktui.channels import open_channels
from kohakuterrarium.terminal.ktui.format import duration, one_line
from kohakuterrarium.terminal.ktui.remote.drives import drive_service
from kohakuterrarium.terminal.ktui.words import say
from kohakuterrarium.terminal.rich.dialogs.drive.format import (
    project_view,
)
from kohakuterrarium.terrarium.drive.models import ActorRef
from kohakuterrarium.terrarium.session.own_order import in_order, saved_order
from kohakuterrarium.utils.logging import get_logger

if TYPE_CHECKING:
    from kohakuterrarium.terminal.ktui.shell.shell import Entry, KtuiShell

logger = get_logger(__name__)

# drives are read from the service at most this often (seconds)
DRIVE_EVERY = 3.0


def graph_of(shell: "KtuiShell") -> Any:
    entry = shell.entries.get(shell.focus_id)
    try:
        return shell.engine.get_graph(entry.creature.graph_id) if entry else None
    except (KeyError, AttributeError):
        return None


def _order(shell: "KtuiShell", kind: str) -> list[str]:
    """How the user arranged the "creatures" or the "channels" of the session on screen."""
    entry, engine = shell.entries.get(shell.focus_id), shell.engine
    if entry is None:
        return []
    if getattr(engine, "keeps_running", False):
        return engine.session.order.get(kind) or []
    return saved_order(engine, entry.creature.graph_id)[kind]


def creatures(shell: "KtuiShell") -> "list[tuple[str, Entry]]":
    """The creatures by id, as they stand in the lists of the session."""

    def called(row: "tuple[str, Entry]") -> list[str]:
        return [row[0], *getattr(row[1].creature, "former_ids", ())]

    return in_order(shell.entries.items(), _order(shell, "creatures"), called)


def channels(shell: "KtuiShell") -> list[str]:
    """The names of the channels, as they stand in the lists of the session."""
    graph = graph_of(shell)
    if graph is None:
        return []

    def called(name: str) -> list[str]:
        return [name, *graph.channels[name].former]

    return in_order(open_channels(graph), _order(shell, "channels"), called)


def jobs(shell: "KtuiShell") -> list[dict]:
    """Running tools of every creature, as tree items (enter: Stop / Background)."""
    out = []
    many = len(shell.entries) > 1
    for cid, entry in shell.entries.items():
        for job in entry.view.jobs.values():
            if job.kind != "tool":
                continue
            where = f" · {entry.view.name}" if many else ""
            waits = f" · {job.where}" if job.waits else ""
            out.append(
                {
                    "label": job.name,
                    "icon": "⏵" if job.background else "⚙",
                    "tone": "info",
                    "detail": f"{duration(job.so_far())}{waits}{where}",
                    "value": f"job:{cid}:{job.job_id}",
                }
            )
    return out


def members(shell: "KtuiShell", channel: str) -> set[str]:
    """The ids of the creatures that hear a channel or send to it."""
    graph = graph_of(shell)
    if graph is None:
        return set()
    edges = (*graph.listen_edges.items(), *graph.send_edges.items())
    return {cid for cid, names in edges if channel in names}


def works_in(shell: "KtuiShell", channel: str) -> bool:
    """Whether a creature of a channel works."""
    there = members(shell, channel)
    return any(cid in there and shell.is_busy(e) for cid, e in shell.entries.items())


def at_work_in(shell: "KtuiShell", channel: str) -> str:
    """Who of a channel waits for the user, and who works."""
    there = members(shell, channel)
    asking = {id(p.view) for p in shell.interactions.items}
    waits, works = [], []
    for cid, entry in shell.entries.items():
        if cid not in there:
            continue
        if id(entry.view) in asking:
            waits.append(entry.view.name)
        elif shell.is_busy(entry):
            works.append(entry.view.name)
    said = []
    if waits:
        said.append(say("waiting for your answer: {names}", names=", ".join(waits)))
    if works:
        said.append(say("working: {names}", names=", ".join(works)))
    return " · ".join(said)


def at_work(shell: "KtuiShell", everything: bool) -> str:
    """What the live row says beside the turn: how many calls run (``everything``), and what
    the calls of the creature on screen wait for."""
    entry = shell.entries.get(shell.focus_id)
    here = list(entry.view.jobs.values()) if entry else []
    if away := next((job for job in here if job.away), None):
        return away.where
    waits = [j for j in here if j.holder]
    calls = [
        j for e in shell.entries.values() for j in e.view.jobs.values() if not j.away
    ]
    running = sum(not j.asks for j in calls) - len(waits)
    said = [say("{running} running", running=running)] if everything and running else []
    if any(job.asks for job in here):
        said.insert(0, say("waiting for your answer"))
    if waits:
        behind = sum(1 for j in waits if j.holder == waits[0].holder)
        said.append(
            say(
                "{behind} waiting for {waiting_for}",
                behind=behind,
                waiting_for=waits[0].waiting_for,
            )
        )
    return " · ".join(said)


def running_traces(shell: "KtuiShell") -> list[dict]:
    """Running sub-agents, the newest of each creature first."""
    return [
        {
            "label": trace.name,
            "icon": "◆",
            "tone": "info",
            "detail": one_line(trace.task, 60),
            "value": f"trace:{cid}:{trace.job_id}",
        }
        for cid, entry in shell.entries.items()
        for trace in reversed(list(entry.view.traces.items.values()))
        if trace.running
    ]


class Drives:
    """The focused graph's drives, read from the service in the background (never more often
    than every few seconds); ``rows`` is what the last read found."""

    def __init__(self, shell: "KtuiShell"):
        self.shell = shell
        self.rows: list[dict] = []
        self.error = ""
        self._at = 0.0
        self._task: Any = None

    def again(self) -> None:
        """Something changed: the next poll reads."""
        self._at = 0.0

    def poll(self, on_change: Any) -> None:
        """Starts a read when the last one is old; ``on_change`` runs when it lands."""
        if getattr(self.shell.engine, "drives", None) is None:
            return
        busy = self._task is not None and not self._task.done()
        if busy or time.monotonic() - self._at < DRIVE_EVERY:
            return
        self._at = time.monotonic()
        self._task = self.shell.spawn(self._read(on_change))

    async def fresh(self) -> None:
        """Returns once ``rows`` is what the service says now."""
        self.again()
        self.poll(self.shell.refresh)
        if self._task is not None:
            await asyncio.wait({self._task})

    async def _read(self, on_change: Any) -> None:
        # a failure is shown where drives are, never raised (it would land in the transcript)
        try:
            views = await drive_service(self.shell.engine).list_drives(
                actor=ActorRef("user", "local"),
                graph_id=self.shell.focused.creature.graph_id,
                include_terminal=True,
                is_privileged=True,
            )
            rows, error = [project_view(v) for v in views], ""
        except Exception as exc:
            logger.debug("drives not listed", error=str(exc))
            rows, error = [], one_line(str(exc), 60)
        if (rows, error) != (self.rows, self.error):
            self.rows, self.error = rows, error
            on_change()

    def close(self) -> None:
        if self._task is not None:
            self._task.cancel()
