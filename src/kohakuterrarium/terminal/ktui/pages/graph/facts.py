"""What the Graph page says in words: the row and the column it is on, the session's totals
and the last messages on the channels."""

import time
from datetime import datetime
from typing import TYPE_CHECKING, Any

import kohakuterrarium.terminal.ktui.frame.data as data
from kohakuterrarium.core.memory.model import SESSION
from kohakuterrarium.llm.cost import add_cost, no_cost
from kohakuterrarium.session.machines.holder import HOST_NODE
from kohakuterrarium.terminal.ktui.format import (
    clock,
    headed,
    one_line,
    said_line,
    tokens,
)
from kohakuterrarium.terminal.ktui.guests import guest_of
from kohakuterrarium.terminal.ktui.history.spent import money
from kohakuterrarium.terminal.ktui.pages.graph import growth
from kohakuterrarium.terminal.ktui.pages.graph.attention import mode_words
from kohakuterrarium.terminal.ktui.pages.graph.budding import bud_of
from kohakuterrarium.terminal.ktui.pages.graph.picture import state
from kohakuterrarium.terminal.ktui.pages.graph.team import LISTEN, SEND, Spot, Team
from kohakuterrarium.terminal.ktui.pages.sections import Section
from kohakuterrarium.terminal.ktui.pages.work.memory import notes_in
from kohakuterrarium.terminal.ktui.remote.absence import absence_of, machine_of
from kohakuterrarium.terminal.ktui.words import many, say

if TYPE_CHECKING:
    from kohakuterrarium.terminal.ktui.shell.shell import KtuiShell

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
        return say(
            "{who} sends to and listens to #{channel}.", who=who, channel=at.channel
        )
    if sends:
        return say(
            "{who} sends to #{channel} and does not listen.",
            who=who,
            channel=at.channel,
        )
    if listens:
        return say(
            "{who} listens to #{channel} and cannot send.", who=who, channel=at.channel
        )
    return say("{who} is not on #{channel}.", who=who, channel=at.channel)


def _reach(team: Team, cid: str, other: str | None) -> str:
    name, to = team.names.get(cid, cid), team.reach.get(cid, ())
    if other is not None and other != cid:
        if other in to:
            whom = team.names[other]
            return say(
                "{name} can message {whom} directly, and {whom} can answer.",
                name=name,
                whom=whom,
            )
        whom = team.names.get(other, other)
        return say("{name} cannot message {whom} directly.", name=name, whom=whom)
    if len(to) == len(team.names) - 1:
        return say("{name} can message everyone here without a channel.", name=name)
    return say(
        "{name} can message without a channel: {list}.",
        name=name,
        list=_list([team.names[c] for c in to]),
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
        out.append((say("Memory"), rows))
    return out


def _note_name(note: dict) -> str:
    place = note["where"]
    return note["name"] if place == SESSION else f"{note['name']} ({say(place)})"


def _in_a_line(rows: list[tuple[str, str]]) -> str:
    return "  ·  ".join(headed(name, value) for name, value in rows)


def brief(shell: "KtuiShell", team: Team, at: Spot) -> list[str]:
    """:func:`about` in a few lines."""
    lines = []
    if at.channel is not None:
        rows = channel_rows(team, at.channel)
        lines.append(f"#{at.channel}  {_in_a_line(rows)}")
    entry = shell.entries.get(at.column or at.direct or "")
    if entry is not None:
        usage, pct = entry.view.usage, entry.view.usage.context_pct()
        parts = [entry.view.name, state(shell, entry)[2]]
        if (away := absence_of(entry.creature)) is not None:
            if away.machine != HOST_NODE:
                parts.append(say("on {machine}", machine=away.machine))
            parts += [away.later] if away.later else []
        elif guest_of(entry.creature) is not None:
            parts.append(say(OUTSIDE))
        else:
            parts += [say("on {machine}", machine=on) for _, on in _machine(entry)]
            parts.append(_model(usage.model)[0])
            parts += [say("context {pct}%", pct=pct)] if pct is not None else []
            parts.append(
                say("{n} tokens", n=tokens(usage.tokens_in + usage.tokens_out))
            )
        lines.append(" · ".join(parts))
        if at.row is None:
            wired = _wired(team, at.column)
            lines.append(_in_a_line(wired))
            origin = _origin(shell, team, at.column)
            lines.append(_in_a_line(origin))
    return lines


def channel_rows(team: Team, name: str) -> Rows:
    rows = [(say("for"), team.channels[name])] if team.channels.get(name) else []
    rows += [
        (say("sends"), _list(team.on(name, SEND))),
        (say("listens"), _list(team.on(name, LISTEN))),
        (say("created by"), _maker(team, team.creators.get(name))),
    ]
    rows += _reading(team, name)
    return rows + ([(say("closed"), say(CLOSED))] if name in team.closed else [])


def _reading(team: Team, name: str) -> Rows:
    """Who reads its messages at once, where the channel or a member of it says so."""
    said = team.reading.get(name) or {}
    found = [mode_words(said["mode"])] if "mode" in said else []
    for who, one in (said.get("members") or {}).items():
        if "mode" in one:
            found.append(f"{team.names.get(who, who)}: {mode_words(one['mode'])}")
    return [(say("read at once"), " · ".join(found))] if found else []


def _maker(team: Team, cid: str | None) -> str:
    return team.names.get(cid, cid) if cid else say(THE_USER)


def _origin(shell: "KtuiShell", team: Team, cid: str) -> Rows:
    """Who created it, and how far its own team may grow."""
    parent, limits = team.parents.get(cid), growth.growth(shell.entries[cid].creature)
    rows = [(say("created by"), _maker(team, parent))]
    if of := bud_of(shell.entries[cid].creature):
        rows.append((say("came out of"), of["name"]))
    if limits is not None:
        rows += growth.rows(limits, len(team.below(cid)))
    return rows


def _creature(shell: "KtuiShell", team: Team, cid: str) -> Rows:
    entry = shell.entries[cid]
    if (away := absence_of(entry.creature)) is not None:
        rows = [(say("state"), str(away))]
        if away.machine != HOST_NODE:
            rows.append((say("machine"), away.machine))
        rows += [(say("then"), away.later)] if away.later else []
        rows += [(say("reason"), away.failed)] if away.failed else []
        return rows + _wired(team, cid) + _origin(shell, team, cid)
    if guest_of(entry.creature) is not None:
        rows = [(say("state"), state(shell, entry)[2]), (say("agent"), say(OUTSIDE))]
        rows += _machine(entry)
        return rows + _wired(team, cid) + _origin(shell, team, cid)
    usage = entry.view.usage
    model, provider = _model(usage.model)
    cost = usage.whole_cost()
    rows = [
        (say("state"), state(shell, entry)[2]),
        *_machine(entry),
        (say("model"), model),
        (say("provider"), provider),
        (say("context"), usage.context_words() or EMPTY),
        (
            say("prompt"),
            say(
                "{prompt} tokens, {cached} cached",
                prompt=tokens(usage.tokens_in),
                cached=tokens(usage.cached),
            ),
        ),
        (say("completion"), say("{n} tokens", n=tokens(usage.tokens_out))),
    ]
    if shell.asks.now(entry) is None:
        shell.asks.look(entry)
    asks = shell.asks.words(entry)
    rows += [(say("before changes"), asks)] if asks else []
    rows += [(say("cost"), money(cost, 3))] if any(cost.values()) else []
    if entry.view.queued_count:
        rows.append(
            (
                say("queued"),
                many(entry.view.queued_count, "{n} message", "{n} messages"),
            )
        )
    return rows + _wired(team, cid) + _origin(shell, team, cid)


def _machine(entry: Any) -> Rows:
    """Where it runs, when that is not the server itself."""
    machine = machine_of(entry.creature)
    return [(say("machine"), machine)] if machine else []


def _wired(team: Team, cid: str) -> Rows:
    return [
        (
            say("sends"),
            _channels(team, cid, SEND),
        ),
        (
            say("listens"),
            _channels(team, cid, LISTEN),
        ),
    ]


def session(shell: "KtuiShell", team: Team, started: float) -> list[Section]:
    """Under the picture: the totals of the session, and what was said last."""
    usages = [e.view.usage for e in shell.entries.values()]
    usages += shell.gone.not_here().values()
    prompt, out = sum(u.tokens_in for u in usages), sum(u.tokens_out for u in usages)
    cached = sum(u.cached for u in usages) * 100 // prompt if prompt else 0
    spent = no_cost()
    for usage in usages:
        add_cost(spent, usage.whole_cost())
    rows = [
        (say("open for"), clock(time.monotonic() - started)),
        (say("runs in"), _where(shell)),
        (
            say("tokens"),
            (
                say(
                    "{count}, {cached}% cached",
                    count=tokens(prompt + out),
                    cached=cached,
                )
                if cached
                else tokens(prompt + out)
            ),
        ),
    ]
    rows += [(say("cost"), money(spent, 3))] if any(spent.values()) else []
    found: list[Section] = [(say("Session"), rows)]
    said = _latest(shell, team)
    if said:
        found.append((say("Latest on the channels"), said))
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
        (f"{at:%H:%M} {m.sender} → #{name}", said_line(_text(m.content), 200))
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


def _channels(team: Team, cid: str, direction: str) -> str:
    on = [f"#{c}" for c in team.channels if team.does(cid, direction, c)]
    return ", ".join(on) or say("none")


def _list(names: list[str]) -> str:
    return ", ".join(names) or say(NOBODY)


def _model(selector: str) -> tuple[str, str]:
    provider, _, name = (selector or "?").partition("/")
    return (name, provider) if name else (provider, EMPTY)


def _where(shell: "KtuiShell") -> str:
    if not getattr(shell.engine, "keeps_running", False):
        return say("in this process")
    session = shell.engine.session
    link = say("connected" if session.connected else "reconnecting…")
    if not session.running:
        link = say("not running there")
    return f"{session.base_url} · {link}"
