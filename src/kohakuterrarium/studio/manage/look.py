"""``kt_look``: what is going on in KT, in as few words as possible."""

import asyncio
from collections.abc import Collection, Iterable, Mapping
from contextlib import suppress
from dataclasses import replace
from pathlib import Path
from typing import Any

from kohakuterrarium.core.channel import plain_text, short_id
from kohakuterrarium.errors import ConflictError, KTError, NotFoundError
from kohakuterrarium.session.readonly.target import current_file
from kohakuterrarium.session.repair.damage import damage_told
from kohakuterrarium.session.repair.words import ROWS
from kohakuterrarium.session.run_state import (
    STOP_AWAY,
    STOP_CRASH,
    STOP_ELSEWHERE,
    STOP_SHUTDOWN,
    read_lifecycle,
)
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.studio._runtime import as_engine
from kohakuterrarium.studio.manage import letters
from kohakuterrarium.studio.manage.afar import link
from kohakuterrarium.studio.manage.afar.rows import EXCHANGE, newest_pearls
from kohakuterrarium.studio.manage.caller import Book, Caller, Outcome, Reach
from kohakuterrarium.studio.manage.catalog import projects, saved_sessions, startables
from kohakuterrarium.studio.manage.clock import minute, next_at
from kohakuterrarium.studio.manage.know.look import know, place_of
from kohakuterrarium.studio.manage.know.settings.entry import Here
from kohakuterrarium.studio.manage.know.settings.show import visible
from kohakuterrarium.studio.manage.point.point import look_at_page
from kohakuterrarium.studio.manage.targets import (
    saved_file,
    session_name,
    split_address,
)
from kohakuterrarium.studio.manage.views import (
    Member,
    SessionView,
    find_running,
    places_elsewhere,
    read_again,
    sessions,
)
from kohakuterrarium.studio.node.creature.times import saved_times
from kohakuterrarium.studio.persistence.projects import (
    marks_now,
    out_of_sight,
    session_scope,
)
from kohakuterrarium.studio.persistence.projects.paths import normalize_node
from kohakuterrarium.studio.persistence.session_index.only import EVERYTHING, Only
from kohakuterrarium.studio.persistence.viewer.exchanges import (
    build_exchanges_payload,
    with_times,
)
from kohakuterrarium.studio.persistence.viewer.paths import normalize_session_stem
from kohakuterrarium.terrarium.service.direct import Question

LISTED = 30
# How many saved sessions, newest first, are looked through for open questions.
CLOSED_READ = 500
LINE = 160
# So much of an open question a list of sessions has.
ASKED = 80
PROBLEM = 400
PEARLS = "/?open=pearls"
FOR_USER = " (for the user to decide; what you send to it is kept on its card)"
# Why a saved session is not running, where that was not the user's doing.
_ENDED = {
    STOP_CRASH: "KT ended without notice while it ran",
    STOP_SHUTDOWN: "it ran until KT was closed",
    STOP_AWAY: "it ran on another machine, which is away",
    STOP_ELSEWHERE: "another KT on this computer has it open and runs it",
}


async def look(
    service: Any, reach: Reach, caller: Caller, book: Book, args: dict[str, Any]
) -> Outcome:
    """List or read what the arguments name; several places stand in lines of ``at``."""
    at = str(args.get("at") or "").strip()
    if len(places := at.split("\n")) > 1:
        told = []
        for place in filter(None, map(str.strip, places)):
            try:
                one = await look(service, reach, caller, book, {**args, "at": place})
                told.append(f"== {place}\n{one.text}")
            except KTError as exc:
                told.append(f"== {place}\n{exc}")
        return Outcome("\n\n".join(told))
    search = str(args.get("search") or "").strip()
    last = max(1, min(int(args.get("last") or 3), 20))
    own = session_name(service, caller.home) if caller.home else ""
    if (place := place_of(at)) is not None:
        lines = int(args.get("last") or 0)
        return Outcome(await know(service, reach, *place, search, lines))
    if at == "page":
        return Outcome(await look_at_page(service, reach, search))
    if search:
        return Outcome(await asyncio.to_thread(_saved, reach, search, None, own))
    match at:
        case "" | "running" | "sessions":
            views, unknown = await _others(service, caller)
            return Outcome(_running(views) + unknown)
        case "waiting":
            views, unknown = await _others(service, caller)
            there = {own, *(view.word for view in views)}
            closed = await asyncio.to_thread(_asked_in_closed, reach, there)
            lines = [*_waiting(views, caller), *closed]
            said = "\n".join(lines) or "Nobody waits for an answer."
            return Outcome(said + unknown)
        case "recent":
            return Outcome(await asyncio.to_thread(_saved, reach, "", None, own))
        case "catalog":
            return Outcome(await asyncio.to_thread(_catalog))
        case "projects":
            live = places_elsewhere(await sessions(service))
            return Outcome(await asyncio.to_thread(_projects, reach, live))
    session, rest = split_address(at)
    view = await find_running(service, session)
    if rest.startswith("#"):
        count = max(1, min(int(args.get("last") or 10), 20))
        return Outcome(await _channel(service, reach, session, view, rest[1:], count))
    if view is not None:
        view = await read_again(service, view, last)
        return Outcome(await _session(book, view, rest, last))
    path = await saved_file(reach, session)
    if path is not None:
        return Outcome(await asyncio.to_thread(_file, path, rest, last))
    live = places_elsewhere(await sessions(service))
    project = await asyncio.to_thread(_project_id, reach, at, live)
    if project is not None:
        return Outcome(await asyncio.to_thread(_saved, reach, "", project, own))
    if any(at == entry.id for entry in visible(Here(service, reach))):
        return Outcome(await know(service, reach, "settings", at, ""))
    raise NotFoundError(
        f"Nothing is called {at!r}. kt_look without arguments lists what runs, "
        "at='recent' what is saved"
    )


async def glance(
    service: Any,
    reach: Reach,
    caller: Caller,
    since: float,
    earlier: Mapping[str, float],
) -> tuple[str, str]:
    """What runs now, and the saved sessions that something happened in after ``since``.

    Those of a machine in ``earlier`` count from its time on.
    """
    views, unknown = await _others(service, caller)
    own = session_name(service, caller.home) if caller.home else ""
    only = Only(since=since, earlier=tuple(sorted(earlier.items())))
    saved = await asyncio.to_thread(_saved_lines, reach, "", None, own, only)
    return _running(views) + unknown, "\n".join(saved) or "- none"


def cut(text: Any, limit: int = LINE) -> str:
    """``text`` on one line, no longer than ``limit``."""
    line = " ".join(str(text or "").split())
    return line if len(line) <= limit else line[: limit - 1] + "…"


def creature_state(member: Member) -> str:
    """What a creature does now, in a word or two."""
    turn, question = member.turn, member.question
    if not member.running:
        return "stopped"
    if question is not None and question.is_approval:
        return "waits for the user's approval"
    if question is not None:
        return _asks(question)
    outage = turn.get("outage")
    if outage and not outage["who"]:
        at = minute(outage["at"])
        return f"waits: {outage['service']} does not answer, asks it again at {at}"
    state = turn.get("state") or "idle"
    if state in ("failed", "stopped") and member.problem:
        limits = " (kt_look at='guide/cost' says where limits are set)"
        more = limits if "the plugin budget" in member.problem else ""
        return f"{state}: {cut(member.problem, PROBLEM)}{more}"
    if state == "interrupted" and turn.get("cut_off"):
        return (
            "cut off in its turn; waits for nothing, goes on when somebody writes to it"
        )
    if state == "completed":
        state = "ready, its last turn is done"
    elif turn.get("job"):
        state = f"runs {turn['job']}"
    return "; ".join((state, *map(_asks, member.questions)))


def _asks(question: Question) -> str:
    """A question in a few words."""
    title = cut(question.text.partition("\n")[0])
    if question.for_user:
        return f"hands in {question.id} for the user to decide: {title}"
    return f"asks {question.id}: {title}"


def member_line(member: Member) -> str:
    """A creature, the other machine it is on, and what it does."""
    state = creature_state(member)
    if member.times and not member.away:
        state += f"; wakes {' and '.join(one['when'] for one in member.times)}"
    if not member.machine:
        return f"{member.name} {state}"
    if not member.away:
        return f"{member.name} on {member.machine}: {state}"
    later = "; a message waits for it" if member.waits else ""
    return f"{member.name} on {member.machine}, which is away{later}, was {state}"


async def _others(service: Any, caller: Caller) -> tuple[list[SessionView], str]:
    """The running sessions without the one the caller lives in.

    The words behind them say it when those of other machines are not known.
    """
    unknown = ""
    try:
        views = await sessions(service, sure=True)
    except ConflictError as exc:
        views, unknown = await sessions(service), f"\n{exc}"
    views = [view for view in views if caller.home not in view.graphs]
    engine = as_engine(service)
    for view in views:
        lives = (letters.manager_of(engine, member.id) for member in view.members)
        view.home_of = next(filter(None, lives), "")
    return views, unknown


def _place(view: SessionView) -> str:
    """Where a session works, when that is known."""
    return f" in {view.folder}{_on(view.folder_on)}" if view.folder else ""


def _on(machine: str | None) -> str:
    return f" on {machine}" if machine else ""


def _running(views: list[SessionView]) -> str:
    lines = []
    for view in views:
        if view.is_studios:
            continue
        states = "; ".join(map(member_line, view.members))
        home = f", home of the Gems {view.home_of}" if view.home_of else ""
        title = f'"{cut(view.title, 60)}"{home}{_place(view)}'
        lines.append(f"{view.word} {title}: {states}")
    return "\n".join(lines) or "No session is running."


def _waiting(views: list[SessionView], caller: Caller) -> list[str]:
    lines = []
    for view, member in ((view, one) for view in views for one in view.members):
        away = f" ({member.machine} is away)" if member.away else ""
        for question in member.questions:
            if not question.is_approval:
                lines.append(_question(question, member, view) + away)
            elif caller.kind == "symbiont":
                about = f": {cut(question.detail, EXCHANGE)}" if question.detail else ""
                line = f"{view.word}/{member.name} waits for approval of "
                lines.append(f"{line}{question.tool}{about}{away}")
    return lines


def _asked_in_closed(reach: Reach, running: Collection[str]) -> list[str]:
    """The open questions of saved sessions that do not run."""
    index = saved_sessions(reach)
    _, locations = session_scope(index, None, user_id=reach.user_id)
    only = Only(studio=True)
    page = index.list(limit=CLOSED_READ, locations=locations, only=only)
    return [
        f'{row["name"]}/{one["id"]} from {one["creature"]} in {row["name"]} '
        f'"{cut(row.get("title"), 60)}" (does not run)'
        f'{FOR_USER if one.get("for_user") else ""}: {one["text"]}'
        for row in page.rows
        if row["name"] not in running
        for one in row.get("questions") or ()
    ]


def _question(question: Question, member: Member, view: SessionView) -> str:
    line = f'{question.id} from {member.name} in {view.word} "{view.title}"'
    line += f"{FOR_USER if question.for_user else ''}: {question.text}"
    if question.waits:
        line += " (stands still until it has the answer)"
    if question.choices:
        labels = [str(c.get("label") or c.get("id")) for c in question.choices]
        if question.own_words:
            labels.append("or in your own words")
        line += f" [{' | '.join(labels)}]"
    return line


async def _session(book: Book, view: SessionView, rest: str, last: int) -> str:
    channels = ", ".join(f"#{name}" for name in view.channels)
    head = f'{view.word} "{view.title}"{_place(view)}'
    lines = [head + (f", channels {channels}" if channels else "")]
    wanted = [view.member(rest)] if rest else view.members
    for member in wanted:
        if member.away:
            lines.append(f"\n{member_line(member)}. What was known last:")
            lines += await asyncio.to_thread(_known_last, member, last)
            continue
        about = ", ".join(
            filter(None, (member.model, member.machine and f"on {member.machine}"))
        )
        place = f" ({about})" if about else ""
        screens = ", ".join(member.screens)
        works = f"; its screen: {screens}" if screens else ""
        lines.append(f"\n{member.name}{place}: {creature_state(member)}{works}")
        lines += [
            f"Wakes {one['when']} by itself as long as it runs ({one['id']})"
            f"{next_at(one['at'])}: {cut(one['prompt'])}"
            for one in member.times
        ]
        said = await member.timed_exchanges(last)
        lines += _exchange_lines(said) + _made(await member.made())
    book.saw(view, [one.name for one in wanted if not one.away])
    return "\n".join(lines)


def _known_last(member: Member, last: int) -> list[str]:
    """What a creature whose machine is away said, from the copy on this computer."""
    try:
        path = current_file(member.saved)
        for name in (member.name, *member.aliases) if path.exists() else ():
            with suppress(NotFoundError):
                payload, made = _exchanges(path, name, last)
                return _exchange_lines(payload["exchanges"]) + made or ["(nothing)"]
    except KTError as exc:
        return [str(exc)]
    return ["(nothing)"]


async def _channel(
    service: Any,
    reach: Reach,
    session: str,
    view: SessionView | None,
    name: str,
    last: int,
) -> str:
    """What was said in a channel, each message with the id an answer names."""
    if view is None or view.is_away:
        path = await saved_file(reach, view.word if view else session)
        if path is None:
            raise NotFoundError(f"No session is called {session!r}")
        rows = await asyncio.to_thread(saved_channel, path, name, last)
    elif name not in view.channels:
        raise _no_channel(name, view.channels)
    elif view.far:
        engine = as_engine(service)
        rows = await link.ask(
            engine, "channel", session_id=view.id, channel=name, last=last
        )
    else:
        rows = await service.channel_history(view.id, name, limit=last, recorded=True)
    return "\n".join(map(_channel_line, rows)) or f"Nothing was said in #{name} yet."


def saved_channel(path: Path, name: str, last: int) -> list[dict[str, Any]]:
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
    when = minute(float(row.get("ts") or 0))
    head = (
        f"[{when}] {row.get('sender') or ''} #{short_id(row.get('message_id') or '')}"
    )
    if quote := row.get("quote"):
        head += f' (answers {quote["sender"]}: "{cut(quote["text"], 60)}")'
    return f"{head}: {cut(plain_text(row.get('content')), EXCHANGE)}"


def _exchanges(
    path: Path, agent: str | None, last: int
) -> tuple[dict[str, Any], list[str]]:
    """The last exchanges that a file holds of a creature, and what it made."""
    with damage_told(path):
        store = SessionStore.open_readonly(path)
        try:
            name = normalize_session_stem(path)
            payload = build_exchanges_payload(store, name, agent=agent, limit=last)
            agent = payload["agent"]
            payload["exchanges"] = with_times(store, agent, payload["exchanges"])
            payload["times"] = saved_times(store, agent)
            payload["until"] = read_lifecycle(store).get("updated_at")
            return payload, _made(newest_pearls(store, agent))
        finally:
            store.close(update_status=False)


def _file(path: Path, rest: str, last: int) -> str:
    name = normalize_session_stem(path)
    payload, made = _exchanges(path, rest or None, last)
    ended = _ENDED.get(payload["stop_reason"])
    since = f" since {minute(payload['until'])}" if payload["until"] else ""
    state = f"saved, not running{since}" + (f": {ended}" if ended else "")
    lines = [f'{name} "{payload["title"]}" ({state}), {payload["agent"]}']
    if payload["summary"]:
        lines.append(cut(payload["summary"], EXCHANGE))
    lines += [
        f"Wakes {one['when']} only while it runs, so not now ({one['id']}): "
        f"{cut(one['prompt'])}"
        for one in payload["times"]
    ]
    if payload["times"]:
        lines.append(f"It runs again with kt_start or kt_send to {name}")
    return "\n".join(lines + _exchange_lines(payload["exchanges"]) + made)


def _made(pearls: dict[str, Any]) -> list[str]:
    """The newest Pearls of a creature, in one line."""
    if not pearls:
        return []
    named = ", ".join(f'"{cut(p["title"], 60)}" ({p["kind"]})' for p in pearls["last"])
    return [f"Made {pearls['count']} in all, listed on [Pearls]({PEARLS}): {named}"]


def _exchange_lines(exchanges: list[dict[str, Any]]) -> list[str]:
    lines = []
    for exchange in exchanges:
        by = f"{exchange['by'] or 'event'}: " if "by" in exchange else ""
        when = f"[{minute(at)}] " if (at := exchange.get("at")) else ""
        lines.append(f"> {when}{by}{cut(exchange['user'], EXCHANGE)}")
        lines.append(exchange["reply"] or "(no answer yet)")
    return lines


def _saved(reach: Reach, search: str, project: str | None, own: str) -> str:
    lines = _saved_lines(reach, search, project, own)
    return "\n".join(lines) or "No saved session fits."


def _saved_lines(
    reach: Reach,
    search: str,
    project: str | None,
    own: str,
    only: Only = EVERYTHING,
) -> list[str]:
    """The saved sessions that fit, without ``own``, the one the caller lives in."""
    index = saved_sessions(reach)
    view, locations = session_scope(index, project, user_id=reach.user_id)
    marks = marks_now(index, reach.user_id)
    put_away = []
    if not search and marks.hidden:
        rows = index.matching(locations=locations, only=only)
        away = out_of_sight(marks.hidden, rows, ())
        put_away = [row for row in rows if row["name"] in away]
        only = replace(only, without=away)
    page = index.list(
        search=search,
        limit=LISTED,
        locations=locations,
        only=only,
        first=() if search else marks.pinned,
    )
    lines, passed = [], 0
    for row in page.rows:
        if row["name"] == own:
            passed = 1
            continue
        title = _title(row)
        about = cut(row.get("summary") or row.get("last_user"))
        if damage := row.get("damage"):
            about = f"{ROWS[damage]}. {about}".rstrip()
        place = view.ref_for(row.get("node_id"), row.get("pwd")) or {}
        on = _on(normalize_node(row.get("node_id")))
        where = f" [{place['name']}{on}]" if place.get("name") else ""
        when = minute(str(row.get("last_active") or ""))
        flags = (("pinned", marks.pinned), ("archived", marks.hidden))
        marked = "".join(f" ({flag})" for flag, names in flags if row["name"] in names)
        asks = [cut(one["text"], ASKED) for one in row.get("questions") or ()]
        waits = f" [waits for an answer: {'; '.join(asks)}]" if asks else ""
        lines.append(f'{row["name"]} "{title}"{marked}{where} {when}: {about}{waits}')
    if (more := page.total - passed - len(lines)) > 0:
        lines.append(f"({more} more; search for words to find them)")
    if put_away:
        named = [f'{row["name"]} "{_title(row)}"' for row in put_away[:LISTED]]
        rest = len(put_away) - len(named)
        named += [f"{rest} more, which a search finds"] if rest else []
        lines.append(f"Archived, so not in the lists of the user: {', '.join(named)}")
    return lines


def _title(row: dict[str, Any]) -> str:
    return cut(row.get("title") or row.get("preview"), 60)


def _catalog() -> str:
    lines = [
        f"{entry.name} ({'team' if entry.is_team else 'creature'}, {entry.ref}): "
        f"{cut(entry.description)}"
        for entry in startables()
    ]
    return "\n".join(lines) or "Nothing is installed; kt_start without 'with' works."


def _projects(reach: Reach, live: list[tuple[str, str]]) -> str:
    lines = [
        f"{row['name']}: {row['path']}{_on(row['node'])}, "
        f"{row['session_count']} sessions"
        for row in projects(reach, live)
    ]
    return "\n".join(lines) or "No project is known yet."


def _project_id(reach: Reach, name: str, live: list[tuple[str, str]]) -> str | None:
    for row in projects(reach, live):
        if name in (row["name"], row["id"], row["path"]):
            return row["id"]
    return None


__all__ = ["creature_state", "cut", "glance", "look", "member_line"]
