"""The graph as a matrix: a column for each creature, a row for each channel and for each
creature that messages others without one."""

from typing import TYPE_CHECKING

from kohakuterrarium.terminal.ktui.format import clock, one_line
from kohakuterrarium.terminal.ktui.guests import MARK, guest_of, presence
from kohakuterrarium.terminal.ktui.pages.graph.team import (
    CHANNEL,
    DIRECT,
    LISTEN,
    SEND,
    Spot,
    Team,
)
from kohakuterrarium.terminal.ktui.remote.absence import (
    MARK as AWAY,
    absence_of,
    machine_of,
)
from kohakuterrarium.terminal.ktui.view.signs import ASKS, IDLE, STOPPED, WORKS
from kohakuterrarium.terminal.ktui.words import say

if TYPE_CHECKING:
    from kohakuterrarium.terminal.ktui.shell.shell import Entry, KtuiShell

WAITS = "◷"
SENDS, LISTENS, BOTH = "●", "○", "◉"
FROM, RIGHT, LEFT = "■", "▶", "◀"
ABOUT_MAX = 60


def legend(team: Team) -> str:
    marks = {"SENDS": SENDS, "LISTENS": LISTENS, "BOTH": BOTH}
    said = say("{SENDS} sends   {LISTENS} listens   {BOTH} both", **marks)
    if team.reach:
        direct = say("{FROM}─{RIGHT} messages directly", FROM=FROM, RIGHT=RIGHT)
        said = f"{said}   {direct}"
    return said


def columns(shell: "KtuiShell", team: Team) -> list[dict]:
    return [_creature(shell, cid, name) for cid, name in team.names.items()]


def rows(team: Team, at: Spot) -> list[dict]:
    """On a creature, the rows it has no part in step back."""
    alone = at.column if at.row is None else None
    out = []
    for name, about in team.channels.items():
        cells = {c: _mark(team, c, name) for c in team.names}
        cells = {c: mark for c, mark in cells.items() if mark}
        row = {"label": name, "value": CHANNEL + name, "icon": "#", "cells": cells}
        row |= {"icon_tone": "accent", "detail": one_line(about, ABOUT_MAX)}
        out.append(row)
    order = team.columns
    for cid, to in team.reach.items():
        here = order.index(cid)
        cells = {c: RIGHT if order.index(c) > here else LEFT for c in to}
        cells[cid] = FROM
        row = {"label": team.names[cid], "value": DIRECT + cid, "icon": "→"}
        row |= {"cells": cells, "line": "─", "icon_tone": "agent"}
        row["detail"] = say("messages them directly")
        out.append(row)
    for row in out:
        if alone is not None and alone not in row["cells"]:
            row["tone"] = row["icon_tone"] = "faint"
    return out


def _mark(team: Team, cid: str, channel: str) -> str:
    sends, listens = (team.does(cid, d, channel) for d in (SEND, LISTEN))
    if sends and listens:
        return BOTH
    return SENDS if sends else LISTENS if listens else ""


def _creature(shell: "KtuiShell", cid: str, name: str) -> dict:
    entry = shell.entries[cid]
    icon, tone, doing = state(shell, entry)
    pct = entry.view.usage.context_pct()
    context = say("ctx {pct}%", pct=pct) if pct is not None else say("ctx —")
    if guest_of(entry.creature) is not None:
        context = say("outside KT")
    if machine := machine_of(entry.creature):
        context = f"{context}\n{machine}"
    away = absence_of(entry.creature)
    return {
        "label": name,
        "value": cid,
        "icon": icon,
        "icon_tone": tone,
        "detail": f"{doing}\n{context}" if away is None else away.brief,
    }


def waits_for_service(entry: "Entry") -> bool:
    """The service of its model does not answer it."""
    told = entry.view.outage
    return bool(told) and not told.get("who")


def at_work(entry: "Entry", word: str) -> tuple[str, str]:
    """The mark and word of a busy creature; ``word`` unless it waits for its model."""
    if waits_for_service(entry):
        return WAITS, say("waits for its model")
    return WORKS, word


def runs(entry: "Entry") -> bool:
    """It takes messages; False for one that was stopped."""
    return bool(getattr(entry.agent, "_running", True))


def state(shell: "KtuiShell", entry: "Entry") -> tuple[str, str, str]:
    """A creature's mark, its tone, and what the creature is doing in a word or two."""
    if (away := absence_of(entry.creature)) is not None:
        return AWAY, "muted", str(away)
    if any(p.view is entry.view for p in shell.interactions.items):
        return ASKS, "attention", say("needs you")
    if waits_for_service(entry):
        return WAITS, "attention", say("waits for its model")
    if shell.is_busy(entry):
        jobs = [job for job in entry.view.jobs.values() if not job.by_user]
        if not jobs:
            return WORKS, "running", say("working")
        ran = clock(jobs[-1].so_far())
        return WORKS, "running", f"{one_line(jobs[-1].name, 12)} {ran}"
    return resting(entry)


def resting(entry: "Entry") -> tuple[str, str, str]:
    """:func:`state` of one that does nothing now."""
    if (away := absence_of(entry.creature)) is not None:
        return AWAY, "muted", str(away)
    if (guest := guest_of(entry.creature)) is not None:
        return MARK, "agent", presence(guest)
    if not runs(entry):
        return STOPPED, "muted", say("stopped")
    return IDLE, "running", say("idle")
