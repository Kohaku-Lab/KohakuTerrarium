"""What the Graph page says in words: the row and the column it is on, the session's totals
and the last messages on the channels."""

import time
from datetime import datetime
from typing import TYPE_CHECKING, Any

import kohakuterrarium.builtins.ktui.frame.data as data
from kohakuterrarium.builtins.ktui.absence import absence_of
from kohakuterrarium.builtins.ktui.format import clock, one_line, tokens
from kohakuterrarium.builtins.ktui.guests import guest_of
from kohakuterrarium.builtins.ktui.pages.graph import growth
from kohakuterrarium.builtins.ktui.pages.graph.picture import state
from kohakuterrarium.builtins.ktui.pages.graph.team import LISTEN, SEND, Spot, Team
from kohakuterrarium.builtins.ktui.pages.sections import Section
from kohakuterrarium.builtins.ktui.pages.work.memory import notes_in
from kohakuterrarium.builtins.ktui.spent import money
from kohakuterrarium.core.memory.model import SESSION
from kohakuterrarium.llm.cost import add_cost, no_cost
from kohakuterrarium.utils.counted import counted

if TYPE_CHECKING:
    from kohakuterrarium.builtins.ktui.shell import KtuiShell

EMPTY = "—"
NOBODY = "nobody"
OUTSIDE = "runs outside KT"
THE_USER = "you or the recipe"
CLOSED = "only its creator's team and privileged creatures add members"
LATEST = 5
Rows = list[tuple[str, Any]]


def sentence(team: Team, at: Spot) -> str:
    """How the row and the column of ``at`` belong together; empty on a name."""
    who = team.names.get(at.column or "")
    if at.direct is not None:
        return _reach(team, at.direct, at.column)
    if who is None or at.channel is None:
        return ""
    sends, listens = (team.does(at.column, d, at.channel) for d in (SEND, LISTEN))
    if sends and listens:
        return f"{who} sends to and listens to #{at.channel}."
    if sends:
        return f"{who} sends to #{at.channel} and does not listen."
    if listens:
        return f"{who} listens to #{at.channel} and cannot send."
    return f"{who} is not on #{at.channel}."


def _reach(team: Team, cid: str, other: str | None) -> str:
    name, to = team.names.get(cid, cid), team.reach.get(cid, ())
    if other is not None and other != cid:
        if other in to:
            whom = team.names[other]
            return f"{name} can message {whom} directly, and {whom} can answer."
        return f"{name} cannot message {team.names.get(other, other)} directly."
    if len(to) == len(team.names) - 1:
        return f"{name} can message everyone here without a channel."
    return (
        f"{name} can message without a channel: {_list([team.names[c] for c in to])}."
    )


def about(shell: "KtuiShell", team: Team, at: Spot) -> list[Section]:
    """The channel, then the creature."""
    out: list[Section] = []
    if at.channel is not None:
        rows = channel_rows(team, at.channel)
        out.append((f"# {at.channel}", rows))
    cid = at.column or at.direct
    entry = shell.entries.get(cid or "")
    if entry is None:
        return out
    out.append((entry.view.name, _creature(shell, team, cid)))
    if notes := notes_in(entry):
        rows = [(_note_name(note), one_line(note["text"], 200)) for note in notes]
        out.append(("Memory", rows))
    return out


def _note_name(note: dict) -> str:
    place = note["where"]
    return note["name"] if place == SESSION else f"{note['name']} ({place})"


def brief(shell: "KtuiShell", team: Team, at: Spot) -> list[str]:
    """:func:`about` in a few lines."""
    lines = []
    if at.channel is not None:
        rows = channel_rows(team, at.channel)
        lines.append(f"#{at.channel}  " + "  ·  ".join(f"{k}: {v}" for k, v in rows))
    entry = shell.entries.get(at.column or at.direct or "")
    if entry is not None:
        usage, pct = entry.view.usage, entry.view.usage.context_pct()
        parts = [entry.view.name, state(shell, entry)[2]]
        if (away := absence_of(entry.creature)) is not None:
            parts += [f"on {away.machine}"] + ([away.later] if away.later else [])
        elif guest_of(entry.creature) is not None:
            parts.append(OUTSIDE)
        else:
            parts.append(_model(usage.model)[0])
            parts += [f"context {pct}%"] if pct is not None else []
            parts.append(f"{tokens(usage.tokens_in + usage.tokens_out)} tokens")
        lines.append(" · ".join(parts))
        if at.row is None:
            wired = _wired(team, at.column)
            lines.append("  ·  ".join(f"{k}: {v}" for k, v in wired))
            origin = _origin(shell, team, at.column)
            lines.append("  ·  ".join(f"{k}: {v}" for k, v in origin))
    return lines


def channel_rows(team: Team, name: str) -> Rows:
    rows = [("for", team.channels[name])] if team.channels.get(name) else []
    rows += [
        ("sends", _list(team.on(name, SEND))),
        ("listens", _list(team.on(name, LISTEN))),
        ("created by", _maker(team, team.creators.get(name))),
    ]
    return rows + ([("closed", CLOSED)] if name in team.closed else [])


def _maker(team: Team, cid: str | None) -> str:
    return team.names.get(cid, cid) if cid else THE_USER


def _origin(shell: "KtuiShell", team: Team, cid: str) -> Rows:
    """Who created it, and how far its own team may grow."""
    parent, limits = team.parents.get(cid), growth.growth(shell.entries[cid].creature)
    rows = [("created by", _maker(team, parent))]
    if limits is not None:
        rows += growth.rows(limits, len(team.below(cid)))
    return rows


def _creature(shell: "KtuiShell", team: Team, cid: str) -> Rows:
    entry = shell.entries[cid]
    if (away := absence_of(entry.creature)) is not None:
        rows = [("state", str(away)), ("machine", away.machine)]
        rows += [("then", away.later)] if away.later else []
        return rows + _wired(team, cid) + _origin(shell, team, cid)
    if guest_of(entry.creature) is not None:
        rows = [("state", state(shell, entry)[2]), ("agent", OUTSIDE)]
        return rows + _wired(team, cid) + _origin(shell, team, cid)
    usage = entry.view.usage
    pct = usage.context_pct()
    model, provider = _model(usage.model)
    cost = usage.whole_cost()
    rows = [
        ("state", state(shell, entry)[2]),
        ("model", model),
        ("provider", provider),
        (
            "context",
            f"{pct}% of {tokens(usage.max_context)}" if pct is not None else EMPTY,
        ),
        ("prompt", f"{tokens(usage.tokens_in)} tokens, {tokens(usage.cached)} cached"),
        ("completion", f"{tokens(usage.tokens_out)} tokens"),
    ]
    rows += [("cost", money(cost, 3))] if any(cost.values()) else []
    if entry.view.queued_count:
        rows.append(("queued", counted(entry.view.queued_count, "message")))
    return rows + _wired(team, cid) + _origin(shell, team, cid)


def _wired(team: Team, cid: str) -> Rows:
    return [
        ("sends", _list([f"#{c}" for c in team.channels if team.does(cid, SEND, c)])),
        (
            "listens",
            _list([f"#{c}" for c in team.channels if team.does(cid, LISTEN, c)]),
        ),
    ]


def session(shell: "KtuiShell", team: Team, started: float) -> list[Section]:
    """Under the picture: the totals of the session, and what was said last."""
    usages = [e.view.usage for e in shell.entries.values()]
    prompt, out = sum(u.tokens_in for u in usages), sum(u.tokens_out for u in usages)
    cached = sum(u.cached for u in usages) * 100 // prompt if prompt else 0
    spent = no_cost()
    for usage in usages:
        add_cost(spent, usage.whole_cost())
    rows = [
        ("open for", clock(time.monotonic() - started)),
        ("running", _where(shell)),
        ("tokens", tokens(prompt + out) + (f", {cached}% cached" if cached else "")),
    ]
    rows += [("cost", money(spent, 3))] if any(spent.values()) else []
    found: list[Section] = [("Session", rows)]
    said = _latest(shell, team)
    if said:
        found.append(("Latest on the channels", said))
    return found


def _latest(shell: "KtuiShell", team: Team) -> Rows:
    graph = data.graph_of(shell)
    found = []
    for name in team.channels:
        try:
            channel = shell.engine.channel(graph.graph_id, name)
        except KeyError:
            continue
        for message in list(getattr(channel, "history", None) or [])[-LATEST:]:
            found.append((_when(message.timestamp), name, message))
    found.sort(key=lambda f: f[0], reverse=True)
    return [
        (f"{at:%H:%M} {m.sender} → #{name}", one_line(_text(m.content), 200))
        for at, name, m in found[:LATEST]
    ]


def _when(at: Any) -> datetime:
    if isinstance(at, str):
        try:
            at = datetime.fromisoformat(at)
        except ValueError:
            at = None
    return at.astimezone() if isinstance(at, datetime) else datetime.now().astimezone()


def _text(content: Any) -> str:
    if isinstance(content, list):
        parts = [p.get("text", "") for p in content if isinstance(p, dict)]
        return " ".join(p for p in parts if p)
    return str(content)


def _list(names: list[str]) -> str:
    return ", ".join(names) or NOBODY


def _model(selector: str) -> tuple[str, str]:
    provider, _, name = (selector or "?").partition("/")
    return (name, provider) if name else (provider, EMPTY)


def _where(shell: "KtuiShell") -> str:
    if not getattr(shell.engine, "keeps_running", False):
        return "in this process"
    session = shell.engine.session
    link = "connected" if session.connected else "reconnecting…"
    if not session.running:
        link = "not running there"
    return f"{session.base_url} · {link}"
