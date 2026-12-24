"""The ``kt-ui`` launcher: one docked picker before any session starts, with a group column:

* **running**: sessions in a reachable KT server; picking one offers attach or stop;
* **recent**: saved sessions (type to search); picking one offers resume, rename, delete;
* each catalog source: its creatures and terrariums, to start.

:func:`launch` returns what was chosen as ``(verb, value)``: ``("attach", url|session_id)``,
``("resume", path)``, ``("run", ref)``, ``("install", spec)`` when there is nothing to start yet,
or None when cancelled. :func:`pick_running` is the running-sessions part alone, for
``kt attach``.
"""

import asyncio
from pathlib import Path

from kohakutui import App
from kohakutui.ui import Card, Confirm, Picker, Prompt

from kohakuterrarium.builtins.ktui.format import literal, one_line, size_text
from kohakuterrarium.builtins.ktui.servers import (
    running_sessions,
    server_url,
    stop_session,
)
from kohakuterrarium.builtins.ktui.sessions import (
    damage_in,
    damaged_line,
    recent_sessions,
)
from kohakuterrarium.builtins.ktui.starting import runnables
from kohakuterrarium.builtins.ktui.words import many, say, tell
from kohakuterrarium.computer.desks import delete_desks_of
from kohakuterrarium.session.files import normalize_session_stem
from kohakuterrarium.session.repair.words import UNREADABLE
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.studio.persistence.deletion import (
    delete_saved,
    describe_deletion,
    session_ids,
)
from kohakuterrarium.studio.persistence.store import session_targets_of
from kohakuterrarium.studio.sessions.deleting import count_desks
from kohakuterrarium.studio.sessions.summary.edit import reindex, set_title
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

SEP = "|"
# the package with ready creatures, offered when nothing is installed
STARTER = "@kt-biome"


def _running_items(url: str, sessions: list[dict]) -> list[dict]:
    items = []
    for s in sessions:
        # the listing gives a count; a full session record gives the creatures
        creatures = s.get("creatures") or []
        if isinstance(creatures, int):
            names = many(creatures, "{n} creature", "{n} creatures")
        else:
            names = ", ".join(
                str(c.get("name", "")) for c in creatures if isinstance(c, dict)
            )
        items.append(
            {
                "label": str(s.get("name") or s["session_id"]),
                "detail": one_line(f"{names or '—'} · {s['session_id']}", 60),
                "value": f"attach:{url}{SEP}{s['session_id']}",
                "group": say("running"),
            }
        )
    return items


def _runnable_items() -> list[dict]:
    return [
        {
            "label": f"{e.icon} {e.name}",
            "detail": one_line(e.about, 60),
            "value": f"run:{e.action.partition(':')[2]}",
            "group": say("start something new"),
        }
        for e in runnables()
    ]


async def _picker(app: App, items: list[dict], title: str) -> str | None:
    answer = await app.run_dialog_async(
        Picker(
            items=items,
            title=title,
            placeholder=say("type to search"),
            sidebar=True,
            max_visible=14,
        )
    )
    return str(answer) if answer else None


async def _saved(app: App, path: str, called: str) -> tuple[str, str] | None:
    """Resume / rename / delete for one saved session, as far as its file allows it; None goes
    back to the list."""
    name = normalize_session_stem(Path(path))
    damage = await asyncio.to_thread(damage_in, path)
    items = [
        {"label": say("resume"), "value": "resume"},
        {"label": say("rename"), "value": "rename"},
        {"label": say("delete"), "value": "delete", "tone": "error"},
        {"label": say("‹ back"), "value": "back"},
    ]
    title = say("Session {name}", name=called)
    if damage:
        title = damaged_line(path, damage)
        items.pop(1)
    if damage == UNREADABLE:
        items.pop(0)
    choice = await app.run_dialog_async(Picker(items=items, title=title))
    match choice:
        case "resume":
            return ("resume", path)
        case "rename":
            title = await app.run_dialog_async(
                Prompt(question=say("New title for {name}", name=called))
            )
            if title and str(title).strip():
                store = await asyncio.to_thread(SessionStore, path)
                try:
                    await set_title(store, str(title).strip())
                    await reindex(store)
                finally:
                    await asyncio.to_thread(store.close, update_status=False)
                app.notify(say("renamed: {title}", title=str(title).strip()), "success")
        case "delete":
            await _delete(app, name)
    return None


async def _delete(app: App, name: str) -> None:
    """Delete a session once confirmed; its pictures and other files only when chosen."""
    about = await asyncio.to_thread(describe_deletion, name)
    sessions = await asyncio.to_thread(session_ids, session_targets_of(name))
    if about is None:
        app.notify(say("{name} is not there any more", name=name), "warning")
        return
    lines = [say("This cannot be undone.")]
    actions = [
        {"id": "keep", "label": say("Delete")},
        {"id": "back", "label": say("Back")},
    ]
    if about["files"] and about["shown_elsewhere"]:
        lines.append(
            say("Another session may show its pictures and other files: they stay.")
        )
    elif about["files"]:
        size = size_text(about["bytes"])
        lines.append(
            say(
                "Its pictures, videos and other files: {files} ({size}).",
                files=about["files"],
                size=size,
            )
        )
    elif about["node"] and not about["shown_elsewhere"]:
        lines.append(
            say(
                "{node} may have pictures, videos and other files of it.",
                node=literal(about["node"]),
            )
        )
    if desks := await count_desks(sessions):
        lines.append(say("Its creatures' desktops: {desks}.", desks=desks))
    files = (about["files"] or about["node"]) and not about["shown_elsewhere"]
    if desks or files:
        actions[0]["label"] = say("Delete, keep these")
        actions.insert(1, {"id": "all", "label": say("Delete with these")})
    if about["pearls"]:
        lines.append(say("Its pearls go with the session; a fork keeps its own."))
    if about["node"]:
        lines.append(
            say(
                "The copy on {node} is deleted when it next connects.",
                node=literal(about["node"]),
            )
        )
    title, body = say("Delete {name}?", name=name), "\n\n".join(lines)
    choice = await app.run_dialog_async(
        Card(title=title, body=body, actions=actions, default="back")
    )
    if choice in ("keep", "all"):
        done = await asyncio.to_thread(delete_saved, name, artifacts=choice == "all")
        told = [say("deleted {name}", name=name)]
        if done.artifacts == "kept":
            told.append(say("its files stay"))
        if choice == "all" and await delete_desks_of(sessions):
            told.append(say("a desktop could not be deleted"))
        app.notify("; ".join(told), "success")


async def _running(app: App, value: str, name: str) -> tuple[str, str] | str | None:
    """Attach / stop for the running session ``name`` (``value``: ``url|session_id``); None
    goes back to the list, ``"stopped"`` after stopping it."""
    url, _, session_id = value.partition(SEP)
    choice = await app.run_dialog_async(
        Picker(
            items=[
                {"label": say("attach"), "value": "attach"},
                {"label": say("stop"), "value": "stop", "tone": "error"},
                {"label": say("‹ back"), "value": "back"},
            ],
            title=say("Running {session_id}", session_id=name),
        )
    )
    if choice == "attach":
        return ("attach", value)
    if choice == "stop":
        sure = await app.run_dialog_async(
            Confirm(
                question=say(
                    "Stop {session_id}? Its creatures stop; it stays saved.",
                    session_id=name,
                )
            )
        )
        if sure:
            error, later = await stop_session(url, session_id)
            if error:
                app.notify(say("not stopped: {why}", why=error), "error")
                return None
            if later:
                app.notify(later, "info")
            else:
                stopped = say("stopped {session_id}", session_id=name)
                app.notify(stopped, "success")
            return "stopped"
    return None


async def launch(
    url: str | None = None, app: App | None = None
) -> tuple[str, str] | None:
    """Runs the launcher in the terminal (inline; ``app``: another one) until something is
    chosen."""
    base = server_url(url)
    running, runnables = await asyncio.gather(
        running_sessions(base), asyncio.to_thread(_runnable_items)
    )
    app = app or App(mode="inline", interrupt="event")
    app.start()
    tell(app)
    try:
        while True:
            items = [
                *_running_items(base, running),
                *(
                    {**i, "group": say("recent"), "value": f"saved:{i['value']}"}
                    for i in await asyncio.to_thread(recent_sessions)
                ),
                *runnables,
            ]
            if not items:
                return ("install", STARTER)
            picked = await _picker(app, items, say("kt-ui · start, resume or attach"))
            if picked is None:
                return None
            verb, _, value = picked.partition(":")
            if verb == "run":
                return (verb, value)
            if verb == "attach":
                called = next(i["label"] for i in items if i["value"] == picked)
                chosen = await _running(app, value, called)
                if chosen == "stopped":
                    running = await running_sessions(base)
                    continue
            else:
                called = next(i["label"] for i in items if i["value"] == picked)
                chosen = await _saved(app, value, called)
            if chosen is not None:
                return chosen
    finally:
        app.stop()


async def pick_running(
    url: str, sessions: list[dict], app: App | None = None
) -> str | None:
    """One of ``sessions`` (running at ``url``) by its id, or None."""
    app = app or App(mode="inline", interrupt="event")
    app.start()
    tell(app)
    try:
        picked = await _picker(
            app, _running_items(url, sessions), say("Attach · {url}", url=url)
        )
    finally:
        app.stop()
    return picked.rpartition(SEP)[2] if picked else None
