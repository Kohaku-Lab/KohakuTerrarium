"""The Work page's list: groups of entries, each entry's ``action`` naming its detail."""

import time
from typing import TYPE_CHECKING, Any

from kohakuterrarium.builtins.cli_rich.dialogs.drive.format import TERMINAL_STATUSES
from kohakuterrarium.builtins.ktui.format import clock, one_line
from kohakuterrarium.builtins.ktui.palette.entry import Entry
from kohakuterrarium.builtins.ktui.trace import STATUS_ICON

if TYPE_CHECKING:
    from kohakuterrarium.builtins.ktui.shell import KtuiShell

NEEDS_YOU, RUNNING, GOALS = "needs you", "running", "goals"
FINISHED, MEDIA, SESSION = "finished", "pictures and sounds", "session"
FINISHED_SHOWN = 20
# of one conversation
MEDIA_SHOWN = 12
MEDIA_ICON = {"image": "▣", "video": "▶", "audio": "♪"}
STATUS_TONE = {"ok": "success", "error": "error", "interrupted": "muted"}

Groups = list[tuple[str, list[Entry]]]


def groups(shell: "KtuiShell", drives: list[dict]) -> Groups:
    """Every group with something in it."""
    over = [d for d in drives if d["status"] in TERMINAL_STATUSES]
    found = [
        (NEEDS_YOU, waiting(shell)),
        (RUNNING, running(shell)),
        (GOALS, [_goal(d) for d in drives if d["status"] not in TERMINAL_STATUSES]),
        (FINISHED, finished(shell, over)),
        (MEDIA, media(shell)),
        (SESSION, session(shell)),
    ]
    return [(title, entries) for title, entries in found if entries]


def waiting(shell: "KtuiShell") -> list[Entry]:
    """Approvals and questions, the oldest first."""
    now = time.monotonic()
    return [
        Entry(
            name=p.view.name or "ktui",
            about=p.title,
            kind=clock(now - p.created),
            action=f"ask:{p.id}",
            icon="!",
            tone="attention",
        )
        for p in shell.interactions.items
    ]


def running(shell: "KtuiShell") -> list[Entry]:
    """Tool calls and sub-agents at work, the oldest first."""
    now = time.monotonic()
    found = []
    for cid, entry in shell.entries.items():
        for job in entry.view.jobs.values():
            agent = job.kind == "subagent"
            made = Entry(
                name=job.name,
                about=one_line(job.detail, 120),
                kind=clock(now - job.started),
                action=f"{'trace' if agent else 'job'}:{cid}:{job.job_id}",
                icon="◆" if agent else "⚙",
                tone="running",
            )
            found.append((job.started, made))
    return [made for _, made in sorted(found, key=lambda f: f[0])]


def finished(shell: "KtuiShell", drives: list[dict]) -> list[Entry]:
    """Tool calls that took a while, sub-agents and goals, the newest first."""
    found = []
    for cid, entry in shell.entries.items():
        for job in entry.view.finished:
            item = (job.name, job.detail, job.took(), f"job:{cid}:{job.job_id}")
            found.append((job.ended or 0.0, _done(job.status, *item)))
        for t in entry.view.traces.items.values():
            if not t.running:
                item = (t.name, t.task, t.took(), f"trace:{cid}:{t.job_id}")
                found.append((t.ended or 0.0, _done(t.status, *item)))
    found.sort(key=lambda f: f[0], reverse=True)
    return [made for _, made in found[:FINISHED_SHOWN]] + [_goal(d) for d in drives]


def _done(status: str, name: str, about: str, took: float, action: str) -> Entry:
    return Entry(
        name=name,
        about=one_line(about, 120),
        kind=clock(took),
        action=action,
        icon=STATUS_ICON.get(status, "·"),
        tone=STATUS_TONE.get(status),
    )


def _goal(drive: dict[str, Any]) -> Entry:
    return Entry(
        name=one_line(str(drive["title"]), 60),
        kind=str(drive["status"]),
        action=f"drive:{drive['drive_id']}",
        icon="◇",
    )


def media(shell: "KtuiShell") -> list[Entry]:
    """The newest pictures, videos and sounds of each conversation."""
    out = []
    for cid, entry in shell.entries.items():
        numbered = list(enumerate(entry.view.artifacts))
        for i, (kind, url, name) in reversed(numbered[-MEDIA_SHOWN:]):
            file = "" if url.startswith("data:") else url.rsplit("/", 1)[-1]
            out.append(
                Entry(
                    name=one_line(name or file or kind, 60),
                    about=entry.view.name,
                    kind=kind,
                    action=f"art:{cid}:{i}",
                    icon=MEDIA_ICON.get(kind, "·"),
                )
            )
    return out


def session(shell: "KtuiShell") -> list[Entry]:
    """The creatures with their figures, then the session's totals."""
    out = []
    for cid, entry in shell.entries.items():
        usage, busy = entry.view.usage, shell.is_busy(entry)
        alive = getattr(entry.agent, "_running", True)
        pct = usage.context_pct()
        out.append(
            Entry(
                name=entry.view.name,
                about=(usage.model or "?").rpartition("/")[2],
                kind=f"{pct}% context" if pct is not None else "",
                action=f"facts:{cid}",
                icon="●" if alive else "○",
                tone="running" if busy else "attention" if alive else None,
            )
        )
    return [*out, Entry(name="totals", about="tokens, health", action="facts:")]
