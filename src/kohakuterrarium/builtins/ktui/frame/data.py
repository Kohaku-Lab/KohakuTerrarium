"""What the pages and the palette list, read from the shell: running tools, sub-agents, the
graph and drives. Plain data (tree items, rows)."""

import time
from typing import TYPE_CHECKING, Any

from kohakuterrarium.builtins.cli_rich.dialogs.drive.format import (
    project_view,
)
from kohakuterrarium.builtins.ktui.channels import open_channels
from kohakuterrarium.builtins.ktui.format import duration, one_line
from kohakuterrarium.builtins.ktui.remote_drives import drive_service
from kohakuterrarium.builtins.ktui.trace import board_label
from kohakuterrarium.terrarium.drive.models import ActorRef
from kohakuterrarium.utils.logging import get_logger

if TYPE_CHECKING:
    from kohakuterrarium.builtins.ktui.shell import KtuiShell

logger = get_logger(__name__)

# drives are read from the service at most this often (seconds)
DRIVE_EVERY = 3.0


def names(shell: "KtuiShell") -> dict[str, str]:
    return {cid: e.view.name for cid, e in shell.entries.items()}


def graph_of(shell: "KtuiShell") -> Any:
    entry = shell.entries.get(shell.focus_id)
    try:
        return shell.engine.get_graph(entry.creature.graph_id) if entry else None
    except (KeyError, AttributeError):
        return None


def jobs(shell: "KtuiShell") -> list[dict]:
    """Running tools of every creature, as tree items (enter: Stop / Background)."""
    out = []
    now = time.monotonic()
    many = len(shell.entries) > 1
    for cid, entry in shell.entries.items():
        for job in entry.view.jobs.values():
            if job.kind != "tool":
                continue
            where = f" · {entry.view.name}" if many else ""
            out.append(
                {
                    "label": job.name,
                    "icon": "⏵" if job.background else "⚙",
                    "tone": "info",
                    "detail": f"{duration(now - job.started)}{where}",
                    "value": f"job:{cid}:{job.job_id}",
                }
            )
    return out


def running_traces(shell: "KtuiShell") -> list[dict]:
    """Running sub-agents, the newest of each creature first."""
    return [
        {
            "label": one_line(board_label(trace), 60),
            "tone": "info",
            "value": f"trace:{cid}:{trace.job_id}",
        }
        for cid, entry in shell.entries.items()
        for trace in reversed(list(entry.view.traces.items.values()))
        if trace.running
    ]


def members(shell: "KtuiShell", channel: str) -> list[dict]:
    """Who listens and who sends on ``channel``."""
    graph = graph_of(shell)
    if graph is None:
        return []
    known = names(shell)
    out = []
    for cid in sorted(graph.creature_ids, key=lambda c: known.get(c, c)):
        listens = channel in graph.listen_edges.get(cid, ())
        sends = channel in graph.send_edges.get(cid, ())
        if listens or sends:
            how = " · ".join(
                w for w, on in (("listens", listens), ("sends", sends)) if on
            )
            out.append(
                {
                    "label": known.get(cid, cid),
                    "icon": "●",
                    "detail": how,
                    "value": f"creature:{cid}",
                }
            )
    return out


def graph_tree(shell: "KtuiShell") -> list[dict]:
    """The focused graph: creatures with what they listen and send on, channels with members."""
    graph = graph_of(shell)
    if graph is None:
        return []
    known, shown = names(shell), open_channels(graph)
    creatures = []
    for cid in sorted(graph.creature_ids, key=lambda c: known.get(c, c)):
        listen = [c for c in shown if c in graph.listen_edges.get(cid, ())]
        send = [c for c in shown if c in graph.send_edges.get(cid, ())]
        parent = graph.parent_links.get(cid)
        kids = [{"label": f"listens  #{c}", "value": f"channel:{c}"} for c in listen]
        kids += [{"label": f"sends    #{c}", "value": f"channel:{c}"} for c in send]
        if parent:
            kids.append(
                {
                    "label": f"child of {known.get(parent, parent)}",
                    "value": f"creature:{parent}",
                }
            )
        busy = cid in shell.entries and shell.is_busy(shell.entries[cid])
        creatures.append(
            {
                "label": known.get(cid, cid),
                "icon": "⚙" if busy else "●",
                "tone": "info" if busy else "success",
                "value": f"creature:{cid}",
                "open": True,
                "children": kids or None,
            }
        )
    channels = []
    for name in shown:
        who, about = members(shell, name), graph.channels[name].description
        channels.append(
            {
                "label": f"#{name}",
                "value": f"channel:{name}",
                "detail": one_line(about, 40) if about else None,
                "open": True,
                "children": [
                    {"label": f"{m['label']}  {m['detail']}", "value": m["value"]}
                    for m in who
                ]
                or None,
            }
        )
    return [
        {
            "label": f"creatures  ({len(creatures)})",
            "value": "group:creatures",
            "open": True,
            "children": creatures or None,
        },
        {
            "label": f"channels  ({len(channels)})",
            "value": "group:channels",
            "open": True,
            "children": channels or None,
        },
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
