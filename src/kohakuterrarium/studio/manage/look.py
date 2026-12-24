"""``kt_look``: what is going on in KT, in as few words as possible."""

import asyncio
from collections.abc import Iterable
from datetime import datetime
from pathlib import Path
from typing import Any

from kohakuterrarium.core.channel import plain_text, short_id
from kohakuterrarium.core.conversation.continuation import selected_branch_view
from kohakuterrarium.errors import NotFoundError
from kohakuterrarium.session.pearls.book import pearl_book
from kohakuterrarium.session.pearls.read import list_pearls
from kohakuterrarium.session.repair.damage import damage_told
from kohakuterrarium.session.repair.words import ROWS
from kohakuterrarium.session.run_state import STOP_AWAY, STOP_CRASH, STOP_SHUTDOWN
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.studio._runtime import as_engine
from kohakuterrarium.studio.manage.caller import Book, Caller, Outcome, Reach
from kohakuterrarium.studio.manage.catalog import projects, saved_sessions, startables
from kohakuterrarium.studio.manage.know.look import know, place_of
from kohakuterrarium.studio.manage.point.point import look_at_page
from kohakuterrarium.studio.manage.targets import (
    find_running,
    members,
    running,
    saved_file,
    session_name,
    session_path,
    split_address,
)
from kohakuterrarium.studio.persistence.projects import session_scope
from kohakuterrarium.studio.persistence.session_index.exchange import recent_exchanges
from kohakuterrarium.studio.persistence.viewer.exchanges import build_exchanges_payload
from kohakuterrarium.studio.persistence.viewer.paths import normalize_session_stem
from kohakuterrarium.studio.sessions.registry import session_pwd
from kohakuterrarium.terrarium.creature.screens import screens_of
from kohakuterrarium.terrarium.service.direct import Question, question_of

LISTED = 30
LINE = 160
EXCHANGE = 1500
PROBLEM = 400
MADE = 5
PEARLS = "/?open=pearls"
# Why a saved session is not running, where that was not the user's doing.
_ENDED = {
    STOP_CRASH: "KT ended without notice while it ran",
    STOP_SHUTDOWN: "it ran until KT was closed",
    STOP_AWAY: "it ran on another machine, which is away",
}


async def look(
    service: Any, reach: Reach, caller: Caller, book: Book, args: dict[str, Any]
) -> Outcome:
    """List or read what the arguments name."""
    at = str(args.get("at") or "").strip()
    search = str(args.get("search") or "").strip()
    last = max(1, min(int(args.get("last") or 3), 20))
    own = session_name(service, caller.home) if caller.home else ""
    if (place := place_of(at)) is not None:
        return Outcome(await know(service, reach, *place, search))
    if search:
        return Outcome(await asyncio.to_thread(_saved, reach, search, None, own))
    match at:
        case "" | "running":
            return Outcome(_running(service, caller))
        case "waiting":
            return Outcome(_waiting(service, caller))
        case "recent":
            return Outcome(await asyncio.to_thread(_saved, reach, "", None, own))
        case "catalog":
            return Outcome(await asyncio.to_thread(_catalog))
        case "page":
            return Outcome(await look_at_page(service, reach))
        case "projects":
            return Outcome(await asyncio.to_thread(_projects, reach))
    session, rest = split_address(at)
    session_id = find_running(service, session)
    if rest.startswith("#"):
        count = max(1, min(int(args.get("last") or 10), 20))
        return Outcome(await _channel(service, reach, session, rest[1:], count))
    if session_id is not None:
        return Outcome(await _session(service, book, session_id, rest, last))
    path = await saved_file(reach, session)
    if path is not None:
        return Outcome(await asyncio.to_thread(_file, path, rest, last))
    project = await asyncio.to_thread(_project_id, reach, at)
    if project is not None:
        return Outcome(await asyncio.to_thread(_saved, reach, "", project, own))
    raise NotFoundError(
        f"Nothing is called {at!r}. kt_look without arguments lists what runs, "
        "at='recent' what is saved"
    )


def cut(text: Any, limit: int = LINE) -> str:
    """``text`` on one line, no longer than ``limit``."""
    line = " ".join(str(text or "").split())
    return line if len(line) <= limit else line[: limit - 1] + "…"


def creature_state(creature: Any) -> str:
    """What a creature does now, in a word or two."""
    turn = creature.turn_status() or {}
    if not creature.is_running:
        return "stopped"
    question = question_of(creature)
    if question is not None and question.is_approval:
        return "waits for the user's approval"
    if question is not None:
        return f"asks {question.id}: {cut(question.text)}"
    outage = turn.get("outage")
    if outage and not outage["who"]:
        at = _local_minute(outage["at"])
        return f"waits: {outage['service']} does not answer, asks it again at {at}"
    state = turn.get("state") or "idle"
    if state in ("failed", "stopped") and creature.turn_problem:
        limits = " (kt_look at='guide/cost' says where limits are set)"
        more = limits if state == "stopped" else ""
        return f"{state}: {cut(creature.turn_problem, PROBLEM)}{more}"
    if state == "interrupted" and turn.get("cut_off"):
        return "cut off when KT ended; goes on when somebody writes to it"
    if state == "completed":
        return "ready, its last turn is done"
    return f"runs {turn['job']}" if turn.get("job") else state


def live_exchanges(creature: Any, count: int) -> list[dict[str, Any]]:
    """The last exchanges of a running creature, the current one included."""
    conversation = creature.agent.controller.conversation
    messages = conversation.snapshot_messages(preserve_pending_tail=True)
    return recent_exchanges(messages, count, EXCHANGE)


def _running(service: Any, caller: Caller) -> str:
    lines = []
    for session_id, name in running(service).items():
        if session_id == caller.home:
            continue
        creatures = members(service, session_id)
        states = "; ".join(f"{c.name} {creature_state(c)}" for c in creatures)
        folder = session_pwd(service, session_id) or ""
        word = session_name(service, session_id)
        lines.append(f'{word} "{cut(name, 60)}" in {folder}: {states}')
    return "\n".join(lines) or "No session is running."


def _waiting(service: Any, caller: Caller) -> str:
    lines = []
    for session_id, name in running(service).items():
        if session_id == caller.home:
            continue
        for creature in members(service, session_id):
            question = question_of(creature)
            if question is None:
                continue
            word = session_name(service, session_id)
            if question.is_approval:
                if caller.kind == "symbiont":
                    lines.append(_approval(question, word))
                continue
            line = f'{question.id} from {creature.name} in {word} "{name}": '
            line += question.text
            if question.choices:
                labels = (str(c.get("label") or c.get("id")) for c in question.choices)
                line += f" [{' | '.join(labels)}]"
            lines.append(line)
    return "\n".join(lines) or "Nobody waits for an answer."


def _approval(question: Question, session: str) -> str:
    about = f": {cut(question.detail, EXCHANGE)}" if question.detail else ""
    who = f"{session}/{question.creature.name}"
    return f"{who} waits for approval of {question.tool}{about}"


async def _session(
    service: Any, book: Book, session_id: str, rest: str, last: int
) -> str:
    creatures = members(service, session_id)
    graph = as_engine(service).get_graph(session_id)
    channels = ", ".join(f"#{name}" for name in sorted(graph.channels))
    word = session_name(service, session_id)
    head = f'{word} "{running(service).get(session_id)}"'
    head += f" in {session_pwd(service, session_id) or ''}"
    lines = [head + (f", channels {channels}" if channels else "")]
    wanted = [c for c in creatures if not rest or rest in (c.name, c.creature_id)]
    if rest and not wanted:
        names = ", ".join(c.name for c in creatures)
        raise NotFoundError(f"No creature {rest!r} in {word}; there are: {names}")
    for creature in wanted:
        screens = ", ".join(screens_of(creature.agent))
        works = f"; its screen: {screens}" if screens else ""
        lines.append(f"\n{creature.name}: {creature_state(creature)}{works}")
        lines += _exchange_lines(live_exchanges(creature, last))
        lines += await _made_by(creature.agent)
    book.saw(session_path(service, session_id), [c.name for c in wanted])
    return "\n".join(lines)


async def _channel(
    service: Any, reach: Reach, session: str, name: str, last: int
) -> str:
    """What was said in a channel, each message with the id an answer names."""
    session_id = find_running(service, session)
    if session_id is not None:
        there = as_engine(service).get_graph(session_id).channels
        if name not in there:
            raise _no_channel(name, there)
        rows = await service.channel_history(
            session_id, name, limit=last, recorded=True
        )
    else:
        path = await saved_file(reach, session)
        if path is None:
            raise NotFoundError(f"No session is called {session!r}")
        rows = await asyncio.to_thread(_saved_channel, path, name, last)
    return "\n".join(map(_channel_line, rows)) or f"Nothing was said in #{name} yet."


def _saved_channel(path: Path, name: str, last: int) -> list[dict[str, Any]]:
    store = SessionStore.open_readonly(path)
    try:
        rows = store.read_channel_messages(name, last)[0]
        if not rows:
            known = store.channel_ends()
            if name not in known:
                raise _no_channel(name, (c for c in known if not c.startswith("@")))
        return rows
    finally:
        store.close(update_status=False)


def _no_channel(name: str, there: Iterable[str]) -> NotFoundError:
    names = ", ".join(f"#{one}" for one in sorted(there)) or "none"
    return NotFoundError(f"There is no channel #{name}; there are: {names}")


def _channel_line(row: dict[str, Any]) -> str:
    when = datetime.fromtimestamp(float(row.get("ts") or 0)).strftime("%Y-%m-%d %H:%M")
    head = (
        f"[{when}] {row.get('sender') or ''} #{short_id(row.get('message_id') or '')}"
    )
    if quote := row.get("quote"):
        head += f' (answers {quote["sender"]}: "{cut(quote["text"], 60)}")'
    return f"{head}: {cut(plain_text(row.get('content')), EXCHANGE)}"


def _file(path: Path, rest: str, last: int) -> str:
    name = normalize_session_stem(path)
    with damage_told(path):
        store = SessionStore.open_readonly(path)
        try:
            payload = build_exchanges_payload(
                store, name, agent=rest or None, limit=last
            )
            made = _made(store, payload["agent"])
        finally:
            store.close(update_status=False)
    ended = _ENDED.get(payload["stop_reason"])
    state = "saved, not running" + (f": {ended}" if ended else "")
    lines = [f'{name} "{payload["title"]}" ({state}), {payload["agent"]}']
    if payload["summary"]:
        lines.append(cut(payload["summary"], EXCHANGE))
    return "\n".join(lines + _exchange_lines(payload["exchanges"]) + made)


async def _made_by(agent: Any) -> list[str]:
    book = pearl_book(agent)
    if book.store is None:
        return []
    view = selected_branch_view(agent)
    return await book.store.run(_made, book.store, book.creature, view)


def _made(store: Any, name: str, view: dict | None = None) -> list[str]:
    """The newest Pearls of a creature, in one line."""
    pearls = list_pearls(store, name, view)
    if not pearls:
        return []
    named = ", ".join(f'"{cut(p["title"], 60)}" ({p["kind"]})' for p in pearls[-MADE:])
    return [f"Made {len(pearls)} in all, listed on [Pearls]({PEARLS}): {named}"]


def _exchange_lines(exchanges: list[dict[str, Any]]) -> list[str]:
    lines = []
    for exchange in exchanges:
        lines.append(f"> {cut(exchange['user'], EXCHANGE)}")
        lines.append(exchange["reply"] or "(no answer yet)")
    return lines


def _saved(reach: Reach, search: str, project: str | None, own: str) -> str:
    """The saved sessions that fit, without ``own``, the one the caller lives in."""
    index = saved_sessions(reach)
    view, locations = session_scope(index, project, user_id=reach.user_id)
    page = index.list(search=search, limit=LISTED, locations=locations)
    lines, passed = [], 0
    for row in page.rows:
        if row["name"] == own:
            passed = 1
            continue
        title = cut(row.get("title") or row.get("preview"), 60)
        about = cut(row.get("summary") or row.get("last_user"))
        if damage := row.get("damage"):
            about = f"{ROWS[damage]}. {about}".rstrip()
        place = view.ref_for(row.get("node_id"), row.get("pwd")) or {}
        where = f" [{place['name']}]" if place.get("name") else ""
        when = _local_minute(str(row.get("last_active") or ""))
        lines.append(f'{row["name"]} "{title}"{where} {when}: {about}')
    if (more := page.total - passed - len(lines)) > 0:
        lines.append(f"({more} more; search for words to find them)")
    return "\n".join(lines) or "No saved session fits."


def _local_minute(stamp: str) -> str:
    """An ISO time as a clock on this machine shows it."""
    try:
        return datetime.fromisoformat(stamp).astimezone().strftime("%Y-%m-%d %H:%M")
    except ValueError:
        return stamp[:16]


def _catalog() -> str:
    lines = [
        f"{entry.name} ({'team' if entry.is_team else 'creature'}, {entry.ref}): "
        f"{cut(entry.description)}"
        for entry in startables()
    ]
    return "\n".join(lines) or "Nothing is installed; kt_start without 'with' works."


def _projects(reach: Reach) -> str:
    lines = [
        f"{row['name']}: {row['path']}, {row['session_count']} sessions"
        for row in projects(reach)
    ]
    return "\n".join(lines) or "No project is known yet."


def _project_id(reach: Reach, name: str) -> str | None:
    for row in projects(reach):
        if name in (row["name"], row["id"], row["path"]):
            return row["id"]
    return None


__all__ = ["creature_state", "cut", "live_exchanges", "look"]
