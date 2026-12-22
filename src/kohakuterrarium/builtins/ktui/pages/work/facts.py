"""Facts of the session and of one creature, for the end of the Work page."""

import time
from typing import TYPE_CHECKING, Any

import kohakuterrarium.builtins.ktui.frame.data as data
from kohakuterrarium.builtins.ktui.channels import open_channels
from kohakuterrarium.builtins.ktui.format import clock, one_line, tokens
from kohakuterrarium.builtins.ktui.pages.sections import Section

if TYPE_CHECKING:
    from kohakuterrarium.builtins.ktui.shell import Entry, KtuiShell

EMPTY = "—"


def creature_sections(shell: "KtuiShell", cid: str) -> list[Section]:
    entry = shell.entries[cid]
    usage = entry.view.usage
    pct = usage.context_pct()
    model, provider = _model(usage.model)
    context = f"{pct}% of {tokens(usage.max_context)}" if pct is not None else EMPTY
    rows = [
        ("state", _state(shell, entry)),
        ("model", model),
        ("provider", provider),
        ("context", context),
        ("prompt", f"{tokens(usage.tokens_in)} tokens, {tokens(usage.cached)} cached"),
        ("completion", f"{tokens(usage.tokens_out)} tokens"),
        ("queued", f"{entry.view.queued_count} messages"),
    ]
    out: list[Section] = [("facts", entry.view.name, "kv", _fields(rows))]
    wired = _wiring(shell, cid)
    if wired:
        out.append(("channels", "Channels", "kv", _fields(wired)))
    pad = getattr(entry.agent, "scratchpad", None)
    kept = pad.to_dict() if pad is not None else {}
    if kept:
        rows = [(key, one_line(str(value), 200)) for key, value in kept.items()]
        out.append(("pad", "Scratchpad", "kv", _fields(rows)))
    return out


def session_sections(shell: "KtuiShell", started: float) -> list[Section]:
    usages = [e.view.usage for e in shell.entries.values()]
    prompt, out = sum(u.tokens_in for u in usages), sum(u.tokens_out for u in usages)
    usage = [
        ("prompt", tokens(prompt)),
        ("cached", tokens(sum(u.cached for u in usages))),
        ("completion", tokens(out)),
        ("total", tokens(prompt + out)),
    ]
    sections: list[Section] = [
        ("usage", "Tokens", "kv", _fields(usage)),
    ]
    bars = _context_bars(shell)
    if bars:
        sections.append(("context", "Context", "bars", bars))
    sections.append(("health", "Health", "kv", _fields(_health(shell, started))))
    return sections


def _fields(rows: list[tuple[str, Any]]) -> list[dict]:
    return [{"label": label, "value": str(value)} for label, value in rows]


def _model(selector: str) -> tuple[str, str]:
    provider, _, name = (selector or "?").partition("/")
    return (name, provider) if name else (provider, EMPTY)


def _state(shell: "KtuiShell", entry: "Entry") -> str:
    if shell.is_busy(entry):
        return "working"
    return "idle" if getattr(entry.agent, "_running", True) else "stopped"


def _wiring(shell: "KtuiShell", cid: str) -> list[tuple[str, str]]:
    graph = data.graph_of(shell)
    if graph is None or cid not in graph.creature_ids:
        return []
    shown = open_channels(graph)
    edges = (("sends", graph.send_edges), ("listens", graph.listen_edges))
    found = [
        (how, " ".join(f"#{n}" for n in shown if n in table.get(cid, ())))
        for how, table in edges
    ]
    return [(how, names) for how, names in found if names]


def _context_bars(shell: "KtuiShell") -> dict | None:
    """Each creature's last prompt against its context window."""
    known = [(e.view.name, e.view.usage.context_pct()) for e in shell.entries.values()]
    known = [(name, pct) for name, pct in known if pct is not None]
    if not known:
        return None
    return {
        "labels": [name for name, _ in known],
        "series": [{"name": "context %", "data": [pct for _, pct in known]}],
        "max": 100,
    }


def _health(shell: "KtuiShell", started: float) -> list[tuple[str, Any]]:
    entries = shell.entries.values()
    unread = sum(e.view.unread for e in entries)
    unread += sum(c.unread for c in shell.chrome.channels.values())
    return [
        ("open for", clock(time.monotonic() - started)),
        ("connection", _connection(shell)),
        ("stopped", sum(not getattr(e.agent, "_running", True) for e in entries)),
        ("unread", unread),
    ]


def _connection(shell: "KtuiShell") -> str:
    if not getattr(shell.engine, "keeps_running", False):
        return "in this process"
    session = shell.engine.session
    state = "connected" if session.connected else "reconnecting…"
    return f"{session.base_url} · {state}"
