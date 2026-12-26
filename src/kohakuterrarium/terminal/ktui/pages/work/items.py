"""The Work page's list: groups of entries, each entry's ``action`` naming its detail."""

import time
from dataclasses import replace
from typing import TYPE_CHECKING, Any

from kohakuterrarium.terminal.rich.dialogs.drive.format import TERMINAL_STATUSES
from kohakuterrarium.terrarium.drive.words import said_change
from kohakuterrarium.terminal.ktui.format import clock, one_line, waited
from kohakuterrarium.terminal.ktui.frame.left import title_of, whose
from kohakuterrarium.terminal.ktui.pages.work.memory import day_of, notes_in
from kohakuterrarium.terminal.ktui.remote.absence import MARK as AWAY, absence_of
from kohakuterrarium.terminal.ktui.words import say
from kohakuterrarium.core.memory.model import KEPT, SESSION, TEAM
from kohakuterrarium.terminal.ktui.palette.entry import Entry
from kohakuterrarium.terminal.ktui.view.signs import ASKS, WORKS
from kohakuterrarium.terminal.ktui.view.calls.trace import STATUS_ICON
from kohakuterrarium.terrarium.drive.standing import (
    standing_text,
    standing_word,
    stop_text,
)

if TYPE_CHECKING:
    from kohakuterrarium.terminal.ktui.shell.shell import KtuiShell
    from kohakuterrarium.terminal.ktui.view.state import Job

NEEDS_YOU, RUNNING, GOALS = "needs you", "running", "drives"
LEFT = "left running by commands that ended"
ELSEWHERE = "needs you in other sessions"
MEMORY = "memory"
TEAM_MEMORY = "memory, shared with the team"
KEPT_MEMORY = "memory, kept for later sessions"
FINISHED, MEDIA = "finished", "pictures and sounds"
# the kinds of entry (see ``Entry.action``) that end by themselves
RUNS = ("job", "trace", "program")
NOTHING = "none:"
FINISHED_SHOWN = 20
# of one conversation
MEDIA_SHOWN = 12
MEDIA_ICON = {"image": "▣", "video": "▶", "audio": "♪"}
STATUS_TONE = {
    "ok": "success",
    "error": "error",
    "interrupted": "muted",
    "not_started": "muted",
}

Groups = list[tuple[str, list[Entry]]]


def groups(
    shell: "KtuiShell", drives: list[dict], at: str = "", read: "Job | None" = None
) -> Groups:
    """Every group with something in it; at least one entry that says there is nothing.
    ``at``: the entry the list is on, ``read``: its call; it stays while the list is on it.
    """
    over = [d for d in drives if d["status"] in TERMINAL_STATUSES]
    open_ones = [d for d in drives if d["status"] not in TERMINAL_STATUSES]
    held = [d for d in open_ones if (d["stopped"] or {}).get("asks")]
    going = [d for d in open_ones if d not in held]
    cut_off = [one.entry() for one in shell.elsewhere.cut_off]
    found = [
        (NEEDS_YOU, waiting(shell) + cut_off + [_goal(shell, d) for d in held]),
        (ELSEWHERE, [one.entry() for one in shell.elsewhere.items]),
        (RUNNING, running(shell)),
        (LEFT, left_running(shell)),
        (GOALS, [_goal(shell, d) for d in going]),
        (MEMORY, memory(shell)),
        (TEAM_MEMORY, shared_memory(shell, TEAM)),
        (KEPT_MEMORY, shared_memory(shell, KEPT)),
        (FINISHED, finished(shell, over, at, read)),
        (MEDIA, media(shell)),
    ]
    return [(title, entries) for title, entries in found if entries] or [
        (RUNNING, [Entry(say("nothing yet"), say("all is quiet"), action=NOTHING)])
    ]


def with_ended(found: Groups, last: Entry) -> Groups:
    """The groups with ``last``, work that ended and is listed no more, as finished."""
    over = replace(last, kind="", icon="·", tone="muted")
    out = [(t, list(e)) for t, e in found if e[0].action != NOTHING]
    for title, entries in out:
        if title == FINISHED:
            entries.insert(0, over)
            return out
    at = next((i for i, (title, _) in enumerate(out) if title == MEDIA), len(out))
    return [*out[:at], (FINISHED, [over]), *out[at:]]


def waiting(shell: "KtuiShell") -> list[Entry]:
    """Approvals and questions, those that somebody stands still for first."""
    now = time.monotonic()
    return [
        Entry(
            name=p.view.name or "ktui",
            about=p.title,
            kind=waited(now - p.created),
            action=f"ask:{p.id}",
            icon=ASKS,
            tone="attention" if p.waits else "accent",
        )
        for p in shell.interactions.items
    ]


def running(shell: "KtuiShell", of: str = "") -> list[Entry]:
    """Tool calls and sub-agents at work, the oldest first (``of``: only one creature's)."""
    found = []
    for cid, entry in shell.entries.items():
        if of and cid != of:
            continue
        away = absence_of(entry.creature) is not None
        for job in entry.view.jobs.values():
            if job.asks:
                continue
            agent = job.kind == "subagent"
            made = Entry(
                name=job.name,
                about=one_line(job.detail if away else job.told or job.detail, 120),
                # nobody knows how long it runs there, or whether it still does
                kind=say("away") if away else clock(job.so_far()),
                action=f"{'trace' if agent else 'job'}:{cid}:{job.job_id}",
                icon=AWAY if away else "◆" if agent else WORKS,
                tone="muted" if away else "running",
            )
            found.append((job.started, made))
    return [made for _, made in sorted(found, key=lambda f: f[0])]


def left_running(shell: "KtuiShell") -> list[Entry]:
    """What commands left running, also of creatures that are gone."""
    shell.left_running.poll()
    return [
        Entry(
            name=title_of(row),
            about=whose(row),
            kind=row["tool"],
            action=f"program:{row['id']}",
            icon=WORKS,
            tone="running",
        )
        for row in shell.left_running.rows
    ]


def finished(
    shell: "KtuiShell", drives: list[dict], at: str = "", read: "Job | None" = None
) -> list[Entry]:
    """Tool calls that took a while, sub-agents and drives, the newest first, with the one
    the list is on (see :func:`groups`)."""
    found = []
    for cid, entry in shell.entries.items():
        calls = list(entry.view.finished)
        if read is not None and read.ended and at == f"job:{cid}:{read.job_id}":
            calls += [] if read in calls else [read]
        for job in calls:
            item = (job.name, job.detail, job.took(), f"job:{cid}:{job.job_id}")
            found.append((job.ended or 0.0, _done(job.status, *item)))
        for t in entry.view.traces.items.values():
            if not t.running:
                item = (t.name, t.task, t.took(), f"trace:{cid}:{t.job_id}")
                found.append((t.ended or 0.0, _done(t.status, *item)))
    found.sort(key=lambda f: f[0], reverse=True)
    shown = [made for _, made in found[:FINISHED_SHOWN]]
    shown += [made for _, made in found[FINISHED_SHOWN:] if made.action == at]
    return shown + [_goal(shell, d) for d in drives]


def _done(status: str, name: str, about: str, took: float, action: str) -> Entry:
    return Entry(
        name=name,
        about=one_line(about, 120),
        kind=clock(took),
        action=action,
        icon=STATUS_ICON.get(status, "·"),
        tone=STATUS_TONE.get(status),
    )


def _goal(shell: "KtuiShell", drive: dict[str, Any]) -> Entry:
    change = drive.get("status_change")
    names = {cid: entry.view.name for cid, entry in shell.entries.items()}
    moved = change and change["what"] != "started"
    about = changed(change, names) if moved else ""
    if stopped := drive["stopped"]:
        about = " · ".join(filter(None, (stop_text(stopped, say), stopped["last"])))
    stands, at_work = standing_text(drive, say), standing_word(drive) == "waits"
    return Entry(
        name=one_line(str(drive["title"]), 60),
        # Names may be long, and only this part of a row is cut.
        about=stands if at_work else about,
        kind="" if at_work else stands,
        action=f"drive:{drive['drive_id']}",
        icon=WORKS if at_work else "◇",
        tone="running" if at_work else None,
    )


def changed(change: dict[str, Any], names: dict[str, str]) -> str:
    """What happened to a drive last and who did it."""
    return said_change(say, change, names)


def memory(shell: "KtuiShell") -> list[Entry]:
    """The notes the creatures keep, the newest of each first."""
    several = len(shell.entries) > 1
    return [
        Entry(
            name=one_line(note["name"], 60),
            about=one_line(note["text"], 120),
            kind=" ".join(filter(None, (several and entry.view.name, day_of(note)))),
            action=f"note:{cid}:{note['name']}",
            icon="≡",
        )
        for cid, entry in shell.entries.items()
        for note in notes_in(entry)
        if note["where"] == SESSION
    ]


def shared_memory(shell: "KtuiShell", place: str) -> list[Entry]:
    """The notes of the team or the kept ones, once each, however many share them."""
    shared: dict[str, Entry] = {}
    for cid, entry in shell.entries.items():
        for note in notes_in(entry):
            if note["where"] == place:
                row = Entry(
                    name=one_line(note["name"], 60),
                    about=one_line(note["text"], 120),
                    kind=day_of(note),
                    action=f"{place}:{cid}:{note['name']}",
                    icon="≡",
                )
                shared.setdefault(note["change_id"], row)
    return list(shared.values())


def media(shell: "KtuiShell") -> list[Entry]:
    """The newest pictures, videos and sounds of each conversation."""
    out = []
    for cid, entry in shell.entries.items():
        numbered = list(enumerate(entry.view.artifacts))
        for i, (kind, url, name) in reversed(numbered[-MEDIA_SHOWN:]):
            file = "" if url.startswith("data:") else url.rsplit("/", 1)[-1]
            out.append(
                Entry(
                    name=one_line(name or file or say(kind), 60),
                    about=entry.view.name,
                    kind=say(kind),
                    action=f"art:{cid}:{i}",
                    icon=MEDIA_ICON.get(kind, "·"),
                )
            )
    return out
