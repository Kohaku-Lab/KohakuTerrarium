"""The graph as a matrix: a column for each creature, a row for each channel and for each
creature that messages others without one."""

import time
from typing import TYPE_CHECKING

from kohakuterrarium.builtins.ktui.absence import MARK as AWAY, absence_of
from kohakuterrarium.builtins.ktui.format import clock, one_line
from kohakuterrarium.builtins.ktui.guests import MARK, guest_of, presence
from kohakuterrarium.builtins.ktui.pages.graph.team import (
    CHANNEL,
    DIRECT,
    LISTEN,
    SEND,
    Spot,
    Team,
)

if TYPE_CHECKING:
    from kohakuterrarium.builtins.ktui.shell import Entry, KtuiShell

SENDS, LISTENS, BOTH = "●", "○", "◉"
FROM, RIGHT, LEFT = "■", "▶", "◀"
LEGEND = f"{SENDS} sends   {LISTENS} listens   {BOTH} both"
LEGEND_DIRECT = f"{FROM}─{RIGHT} messages directly"
ABOUT_MAX = 60


def legend(team: Team) -> str:
    return f"{LEGEND}   {LEGEND_DIRECT}" if team.reach else LEGEND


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
        row["detail"] = "messages them directly"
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
    context = f"ctx {pct}%" if pct is not None else "ctx —"
    if guest_of(entry.creature) is not None:
        context = "outside KT"
    away = absence_of(entry.creature)
    return {
        "label": name,
        "value": cid,
        "icon": icon,
        "icon_tone": tone,
        "detail": f"{doing}\n{context}" if away is None else away.brief,
    }


def runs(entry: "Entry") -> bool:
    """It takes messages; False for one that was stopped."""
    return bool(getattr(entry.agent, "_running", True))


def state(shell: "KtuiShell", entry: "Entry") -> tuple[str, str, str]:
    """A creature's mark, its tone, and what the creature is doing in a word or two."""
    if (away := absence_of(entry.creature)) is not None:
        return AWAY, "muted", str(away)
    if any(p.view is entry.view for p in shell.interactions.items):
        return "!", "attention", "needs you"
    if shell.is_busy(entry):
        jobs = list(entry.view.jobs.values())
        if not jobs:
            return "⚙", "running", "working"
        ran = clock(time.monotonic() - jobs[-1].started)
        return "⚙", "running", f"{one_line(jobs[-1].name, 12)} {ran}"
    return resting(entry)


def resting(entry: "Entry") -> tuple[str, str, str]:
    """:func:`state` of one that does nothing now."""
    if (away := absence_of(entry.creature)) is not None:
        return AWAY, "muted", str(away)
    if (guest := guest_of(entry.creature)) is not None:
        return MARK, "agent", presence(guest)
    if not runs(entry):
        return "○", "muted", "stopped"
    return "●", "attention", "idle"
