"""The saved sessions that a KT server lists, for ``/resume`` in one of its sessions and for
the launcher of a named server: those of its machines too."""

import time
from collections.abc import AsyncIterator, Callable
from datetime import datetime
from typing import Any

from kohakuterrarium.session.machines.holder import HOST_NODE
from kohakuterrarium.session.run_state import STOP_AWAY, STOP_COMING, STOP_ELSEWHERE
from kohakuterrarium.session.search.query import searched_words
from kohakuterrarium.studio.persistence.listed.in_project import (
    ProjectHere,
    project_here,
)
from kohakuterrarium.studio.persistence.listed.reach import away_words, out_of_reach
from kohakuterrarium.studio.persistence.projects import (
    ProjectView,
    SessionMarks,
    out_of_sight,
)
from kohakuterrarium.studio.persistence.session_index.said.finding import (
    PATIENCE,
    SaidPlaces,
)
from kohakuterrarium.terminal.ktui.format import age, one_line, said_line, who_is_in
from kohakuterrarium.terminal.ktui.remote.resuming import resumed
from kohakuterrarium.terminal.ktui.remote.servers import (
    OPEN,
    client_of,
    is_here,
    refusal,
    said_below,
    shown_name,
    to_decide_by_name,
)
from kohakuterrarium.terminal.ktui.said_search import Look, SavedEntry
from kohakuterrarium.terminal.ktui.words import many, say
from kohakuterrarium.utils.deferred import deferred_module
from kohakuterrarium.utils.network.address import named
from kohakuterrarium.utils.wording.language import system_language

httpx = deferred_module("httpx")

# as many as a server gives at once
MOST = 500
RESUME_SECONDS = 120
CONNECT_SECONDS = 3
Row = dict[str, Any]


async def rows_of(url: str) -> list[Row] | None:
    """The saved sessions of the server at ``url``, the pinned ones and then the newest
    first, those put away last, each with ``to_decide``, how much waits for the user in it;
    None when it does not list them."""
    try:
        async with client_of(url) as http:
            patience = httpx.Timeout(30, connect=CONNECT_SECONDS)
            # what runs on a worker is in the list once its copy was looked at
            asked = {"limit": MOST, "refresh": "true", "pinned_first": "true"}
            response = await http.get("/api/sessions", params=asked, timeout=patience)
            listed = response.raise_for_status().json()["sessions"]
            opened = await http.get(OPEN, timeout=patience)
            waits = to_decide_by_name(opened.raise_for_status().json())
            marks = await _marks_of(http)
    except (httpx.HTTPError, ValueError, KeyError):
        return None
    rows = [row for row in listed if isinstance(row, dict) and row.get("name")]
    away = out_of_sight(marks.hidden, rows, ())
    for row in rows:
        row["pinned"] = not marks.pinned.isdisjoint(names_of(row))
        row["hidden"] = row["name"] in away
        row["to_decide"] = sum(waits.get(name, 0) for name in names_of(row))
    return sorted(rows, key=lambda row: row["hidden"])


async def _marks_of(http: "httpx.AsyncClient") -> SessionMarks:
    """What the user marked there; nothing on a server that knows no marks."""
    try:
        response = await http.get("/api/sessions/marks")
        found = response.raise_for_status().json()
        return SessionMarks(frozenset(found["pinned"]), frozenset(found["hidden"]))
    except (httpx.HTTPError, ValueError, KeyError, TypeError):
        return SessionMarks()


async def project_at(url: str) -> ProjectHere | None:
    """The project of the server at ``url`` that the working folder is in; None for a server
    on another computer, whose folders are not those here."""
    if not is_here(url):
        return None
    try:
        async with client_of(url) as http:
            asked = {"include_hidden": "true"}
            response = await http.get("/api/projects", params=asked, timeout=30)
            records = response.raise_for_status().json()["projects"]
        return project_here(ProjectView(records, {}))
    except (httpx.HTTPError, ValueError, KeyError, TypeError):
        return None


def names_of(row: Row) -> tuple[str, ...]:
    """The names of the parts of the session, on whichever machine."""
    return tuple(str(one["name"]) for one in row.get("parts") or (row,))


def called(row: Row) -> str:
    """What the lists call the session."""
    return one_line(shown_name(row) or row.get("kt_name") or row["name"], 60)


def machines_of(row: Row) -> list[str]:
    """The workers that have a part of the session."""
    nodes = [one.get("node_id") for one in row.get("parts") or (row,)]
    return [node for node in dict.fromkeys(nodes) if node and node != HOST_NODE]


def _where(row: Row) -> str:
    if row.get("stop_reason") == STOP_ELSEWHERE:
        return say("open in another KT")
    if row.get("former_ends"):
        return say("comes back once the KT before this one has closed it")
    if port := row.get("of_port"):
        return say("ran in the KT on port {port}", port=port)
    machines = ", ".join(machines_of(row))
    if not machines:
        return ""
    match row.get("stop_reason"):
        case reason if reason == STOP_AWAY:
            return say("{machine} is away", machine=machines)
        case reason if reason == STOP_COMING:
            return say("comes back on {machine}", machine=machines)
    partly = _is_partly_here(row)
    return say("partly on {machine}" if partly else "on {machine}", machine=machines)


def _open_in(row: Row) -> str:
    """Where else than in the server the session is open, as the server says."""
    found = row.get("open_in") or {}
    said = (found.get("said") or {}).get(system_language())
    return str(said or found.get("text") or "")


def entry_of(row: Row) -> SavedEntry:
    """The session as a line of a list; its action is the name the server knows it by."""
    who = row.get("terrarium_name") or who_is_in(row.get("creatures") or ())
    who = who or who_is_in(row.get("agents") or ())
    turns = many(int(row.get("turn_count") or 0), "{n} turn", "{n} turns")
    asks = row.get("to_decide") or 0
    waits = many(asks, "{n} for you to decide", "{n} for you to decide") if asks else ""
    turns = turns if shown_name(row) else say("nothing said yet")
    giver = (row.get("given") or {}).get("by")
    given = say("from {name}", name=giver) if giver else ""
    said = (
        waits,
        said_line(said_below(row), 60),
        _open_in(row),
        given,
        who,
        turns,
        _where(row),
    )
    keys = ("title", "summary", "preview", "last_user", "last_reply")
    words = (*(row.get(key) for key in keys), row.get("config_path"), row.get("pwd"))
    entry = SavedEntry(
        name=called(row),
        kind=_ago(row.get("last_active")),
        action=str(row["name"]),
        words=" ".join(str(one) for one in words if one),
        files=(str(row["name"]),),
        pinned=bool(row.get("pinned")),
        apart=bool(row.get("hidden")),
    )
    return entry.telling(" · ".join(filter(None, said)))


def _ago(moment: Any) -> str:
    try:
        then = datetime.fromisoformat(str(moment)).timestamp()
    except ValueError:
        return ""
    return age(max(0.0, time.time() - then))


def _part_of(row: Row, query: str) -> str:
    """Where the words of ``query`` were said; a server names no place for what its page
    shows of the session."""
    if said := row.get("said"):
        return str(said.get("text") or "")
    words = searched_words(query.casefold())
    texts = (str(row.get(key) or "") for key in ("preview", "last_user", "last_reply"))
    return next((t for t in texts if any(w in t.casefold() for w in words)), "")


def said_at(url: str) -> Look:
    """What was said in the sessions that the server at ``url`` lists."""

    async def look(query: str) -> AsyncIterator[SaidPlaces]:
        asked = {"search": query, "limit": MOST, "read": "true"}
        before, same = None, 0
        while query.strip():
            async with client_of(url) as http:
                try:
                    response = await http.get("/api/sessions", params=asked, timeout=30)
                    body = response.raise_for_status().json()
                    left, rows = int(body.get("unread") or 0), body["sessions"]
                except (httpx.HTTPError, ValueError, KeyError):
                    return
            parts = {str(row["name"]): _part_of(row, query) for row in rows}
            yield SaidPlaces(parts, left)
            same = same + 1 if left == before else 0
            if not left or same == PATIENCE:
                return
            before = left

    return look


def _path_of(name: str) -> str:
    """Where the server has the saved session ``name``."""
    return f"/api/sessions/{named(name)}"


def _resume_body(row: Row) -> dict[str, str] | None:
    """Where the session goes on: on its machine. A team knows the machines of its parts."""
    machines = machines_of(row)
    if len(row.get("parts") or ()) > 1 or not machines:
        return None
    return {"on_node": machines[0]}


def _is_partly_here(row: Row) -> bool:
    parts = row.get("parts") or (row,)
    return any(one.get("node_id") in (None, "", HOST_NODE) for one in parts)


async def resume(url: str, row: Row, notify: Callable[..., Any]) -> tuple[str, str]:
    """Have the server go on with the session: its id there and "", or "" and why not.
    ``notify`` shows meanwhile what it does."""
    path = f"{_path_of(str(row['name']))}/resume"
    try:
        async with client_of(url) as http:
            if not _is_partly_here(row):
                status = await http.get("/api/lab/status", timeout=30)
                away = out_of_reach(
                    machines_of(row), status.raise_for_status().json() or {}
                )
                if away:
                    return "", away_words(say, called(row), away)

            async def post(at: str) -> Any:
                response = await http.post(
                    at, json=_resume_body(row), timeout=RESUME_SECONDS
                )
                if response.is_error:
                    raise ValueError(refusal(response))
                return response.json()

            made = await resumed(post, path, notify)
            return str(made.get("session", made)["session_id"]), ""
    except (httpx.HTTPError, ValueError, KeyError) as exc:
        return "", str(exc) or type(exc).__name__


async def deletion_of(url: str, name: str) -> dict[str, Any] | None:
    """What deleting the session concerns, as the server says it; None when it is gone."""
    path = f"{_path_of(name)}/deletion"
    try:
        async with client_of(url) as http:
            response = await http.get(path, params={"team": "true"}, timeout=30)
            return response.raise_for_status().json()
    except (httpx.HTTPError, ValueError):
        return None


__all__ = [
    "Row",
    "called",
    "deletion_of",
    "entry_of",
    "machines_of",
    "names_of",
    "project_at",
    "resume",
    "rows_of",
    "said_at",
]
