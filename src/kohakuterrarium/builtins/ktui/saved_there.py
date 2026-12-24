"""The saved sessions that a KT server lists, for ``/resume`` in one of its sessions and for
the launcher of a named server: those of its machines too."""

import time
from datetime import datetime
from typing import Any
from urllib.parse import quote

from kohakuterrarium.builtins.ktui.format import age, one_line
from kohakuterrarium.builtins.ktui.palette.entry import Entry
from kohakuterrarium.builtins.ktui.servers import client_of, refusal
from kohakuterrarium.builtins.ktui.words import many, say
from kohakuterrarium.session.machines import HOST_NODE
from kohakuterrarium.session.run_state import STOP_AWAY, STOP_COMING
from kohakuterrarium.studio.persistence.listed.reach import away_words, out_of_reach
from kohakuterrarium.utils.deferred import deferred_module

httpx = deferred_module("httpx")

# as many as a server gives at once
MOST = 500
RESUME_SECONDS = 120
Row = dict[str, Any]


async def rows_of(url: str) -> list[Row] | None:
    """The saved sessions of the server at ``url``, the newest first; None when it does
    not list them."""
    try:
        async with client_of(url) as http:
            response = await http.get(
                "/api/sessions", params={"limit": MOST}, timeout=30
            )
            listed = response.raise_for_status().json()["sessions"]
    except (httpx.HTTPError, ValueError, KeyError):
        return None
    return [row for row in listed if isinstance(row, dict) and row.get("name")]


def called(row: Row) -> str:
    """What the lists call the session."""
    shown = row.get("title") or row.get("summary") or row.get("preview") or ""
    return one_line(str(shown), 60) or str(row["name"])


def machines_of(row: Row) -> list[str]:
    """The workers that have a part of the session."""
    nodes = [one.get("node_id") for one in row.get("parts") or (row,)]
    return [node for node in dict.fromkeys(nodes) if node and node != HOST_NODE]


def _where(row: Row) -> str:
    machines = ", ".join(machines_of(row))
    if not machines:
        return ""
    match row.get("stop_reason"):
        case reason if reason == STOP_AWAY:
            return say("{machine} is away", machine=machines)
        case reason if reason == STOP_COMING:
            return say("comes back on {machine}", machine=machines)
    return say("on {machine}", machine=machines)


def entry_of(row: Row) -> Entry:
    """The session as a line of a list; its action is the name the server knows it by."""
    who = row.get("terrarium_name") or ", ".join((row.get("creatures") or [])[:3])
    who = who or ", ".join((row.get("agents") or [])[:3])
    shown = row.get("title") or row.get("summary") or row.get("preview")
    turns = many(int(row.get("turn_count") or 0), "{n} turn", "{n} turns")
    asks = len(row.get("questions") or ())
    waits = many(asks, "{n} for you to decide", "{n} for you to decide") if asks else ""
    said = (waits, who, turns if shown else say("nothing said yet"), _where(row))
    keys = ("title", "summary", "preview", "last_user", "said", "last_reply")
    words = (*(row.get(key) for key in keys), row.get("config_path"), row.get("pwd"))
    return Entry(
        name=called(row),
        about=" · ".join(filter(None, said)),
        kind=_ago(row.get("last_active")),
        action=str(row["name"]),
        words=" ".join(str(one) for one in words if one),
    )


def _ago(moment: Any) -> str:
    try:
        then = datetime.fromisoformat(str(moment)).timestamp()
    except ValueError:
        return ""
    return age(max(0.0, time.time() - then))


def items_of(rows: list[Row]) -> list[dict[str, Any]]:
    """The rows as items of the launcher's list."""
    return [
        {
            "label": one.name,
            "detail": " · ".join(filter(None, (one.about, one.kind))),
            "value": one.action,
            "words": one.words,
        }
        for one in map(entry_of, rows)
    ]


def _path_of(name: str) -> str:
    """Where the server has the saved session ``name``."""
    return f"/api/sessions/{quote(name, safe='')}"


def _resume_body(row: Row) -> dict[str, str] | None:
    """Where the session goes on: on its machine. A team knows the machines of its parts."""
    machines = machines_of(row)
    if len(row.get("parts") or ()) > 1 or not machines:
        return None
    return {"on_node": machines[0]}


def _is_partly_here(row: Row) -> bool:
    parts = row.get("parts") or (row,)
    return any(one.get("node_id") in (None, "", HOST_NODE) for one in parts)


async def resume(url: str, row: Row) -> tuple[str, str]:
    """Have the server go on with the session: its id there and "", or "" and why not."""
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
            response = await http.post(
                path, json=_resume_body(row), timeout=RESUME_SECONDS
            )
            if response.is_error:
                return "", refusal(response)
            made = response.json()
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
    "items_of",
    "machines_of",
    "resume",
    "rows_of",
]
