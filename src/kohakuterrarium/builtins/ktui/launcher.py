"""The launcher of ``kt``: one docked picker before any session starts, with a group column:

* **running**: sessions in the KT servers of this machine, or in the named one; enter
  attaches, → offers to stop it;
* **recent**: saved sessions, found by their title and by what was said in them; enter
  resumes, → offers to rename, pin, hide or delete it. Those of a named server are the ones
  it lists, and it does all of that;
* what can be started: creatures and terrariums;
* **hidden sessions**: the saved ones that the user put away.

ctrl+c leaves, as esc does.

:func:`launch` returns what was chosen as ``(verb, value)``: ``("attach", url|session_id)``,
``("resume", path)``, ``("run", ref)``, ``("install", spec)`` when there is nothing to start yet,
or None when cancelled. :func:`pick_running` is the running-sessions part alone, for
``kt attach``.
"""

import asyncio
from collections.abc import Callable, Coroutine
from pathlib import Path
from typing import Any

from kohakutui import App, Event
from kohakutui.ui import Card, Confirm, Node, Picker, Prompt

from kohakuterrarium.builtins.ktui import saved_there
from kohakuterrarium.builtins.ktui.config import KtuiConfig
from kohakuterrarium.builtins.ktui.format import (
    literal,
    one_line,
    reason_line,
    size_text,
)
from kohakuterrarium.builtins.ktui.frame import ground
from kohakuterrarium.builtins.ktui.frame.look import paint
from kohakuterrarium.builtins.ktui.palette.entry import Entry
from kohakuterrarium.builtins.ktui.said_search import (
    Look,
    SaidSearch,
    SavedEntry,
    said_in,
)
from kohakuterrarium.builtins.ktui.server_login import WHY_SECONDS, sign_in
from kohakuterrarium.builtins.ktui.servers import (
    delete_session,
    mark_session,
    rename_session,
    running_everywhere,
    someone_works,
    stop_session,
)
from kohakuterrarium.builtins.ktui.sessions import (
    count_to_decide,
    damage_in,
    damaged_line,
    recent_sessions,
    session_dir,
    why_not_here,
)
from kohakuterrarium.builtins.ktui.starting import runnables
from kohakuterrarium.builtins.ktui.words import many, reason_of, say
from kohakuterrarium.builtins.ktui.words_of_the_engine import tell
from kohakuterrarium.computer.desks import delete_desks_of
from kohakuterrarium.errors import KTError
from kohakuterrarium.session.files import normalize_session_stem
from kohakuterrarium.session.machines.holder import HOST_NODE
from kohakuterrarium.session.repair.words import UNREADABLE
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.studio.persistence.deletion import (
    delete_saved,
    describe_deletion,
    session_ids,
)
from kohakuterrarium.studio.persistence.listed.rows import row_in
from kohakuterrarium.studio.persistence.projects import (
    forget_marks,
    mark_sessions,
    session_marks,
)
from kohakuterrarium.studio.persistence.store import session_targets_of
from kohakuterrarium.studio.sessions.deleting import count_desks
from kohakuterrarium.studio.sessions.summary.edit import reindex, set_title
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

SEP = "|"
# the package with ready creatures, offered when nothing is installed
STARTER = "@kt-biome"


def _running_items(sessions: list[dict]) -> list[dict]:
    """A line for each session, but for those that Studio or a Gems keeps for itself."""
    items = []
    for s in sessions:
        if s.get("kept"):
            continue
        # the listing gives a count; a full session record gives the creatures
        creatures = s.get("creatures") or []
        if isinstance(creatures, int):
            names = many(creatures, "{n} creature", "{n} creatures")
        else:
            names = ", ".join(
                str(c.get("name", "")) for c in creatures if isinstance(c, dict)
            )
        node = s.get("node_id") or HOST_NODE
        where = "" if node == HOST_NODE else say("on {machine}", machine=node)
        asks = count_to_decide(s.get("to_decide") or 0)
        given = str(s.get("name") or "")
        called = one_line(s.get("shown") or given, 60)
        kind = given if given not in (called, names) else ""
        about = (asks, one_line(s.get("about"), 40), kind, names or "—", where)
        items.append(
            {
                "label": called or s["session_id"],
                "detail": one_line(" · ".join(filter(None, about)), 60),
                "value": f"attach:{s['url']}{SEP}{s['session_id']}",
                "words": s["session_id"],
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


def _recent_items(entries: list[Entry], where: str) -> list[dict]:
    """``where`` they are: "saved" on this computer, or "there" on the named server."""
    return [
        {
            "label": e.name,
            "detail": " · ".join(p for p in (e.about, e.kind) if p),
            "value": f"{where}:{e.action}",
            "words": e.words,
            "group": say("hidden sessions" if e.apart else "recent"),
            "more": say("rename, pin, hide, delete"),
        }
        for e in entries
    ]


def _in_order(
    running: list[dict], saved: list[Entry], where: str, runnables: list[dict]
) -> list[dict]:
    """The items of the list; the sessions put away stand at its end."""
    seen, away = ([e for e in saved if e.apart is apart] for apart in (False, True))
    recent, hidden = _recent_items(seen, where), _recent_items(away, where)
    return [*running, *recent, *runnables, *hidden]


async def _picker(
    app: App,
    items: list[dict],
    title: str,
    on_open: Callable[[Node], Any] | None = None,
    section: str = "",
) -> tuple[str, bool] | None:
    """The value chosen, and whether by → for what else can be done with it.

    The list opens at the group ``section`` while it has items.
    """
    groups = {item["group"] for item in items}
    answer = await app.run_dialog_async(
        Picker(
            items=items,
            title=title,
            placeholder=say("type to search"),
            sidebar=True,
            max_visible=14,
            section=section if section in groups else None,
            report_filter=on_open is not None,
        ),
        on_open=on_open,
    )
    if isinstance(answer, dict):
        return str(answer["value"]), bool(answer.get("more"))
    return (str(answer), False) if answer else None


async def _saved(
    app: App, path: str, called: str, running: list[dict], more: bool
) -> tuple[str, str] | None:
    """Resume, or with ``more`` rename / pin / hide / delete, for one saved session;
    None goes back to the list. A damaged one shows what its file allows. The server
    that runs it, among ``running``, goes on with it, renames and deletes it.
    """
    name = normalize_session_stem(Path(path))
    row = await asyncio.to_thread(row_in, session_dir(), Path(path))
    names = row.names if row else (name,)
    url = there = ""
    for one in running:
        # A copy of a worker's session is named by the id, a file made here by its own name.
        for known in {one["saved_name"], one["session_id"]} & {*names}:
            name, url = known, one["url"]
            there = f"{url}{SEP}{one['session_id']}"
    damage = await asyncio.to_thread(damage_in, path)
    if not (damage or more):
        return await _resumed(app, path, there)
    marks = await asyncio.to_thread(session_marks, strict=False)
    pinned = not marks.pinned.isdisjoint(names)
    hidden = not marks.hidden.isdisjoint(names)
    items = _what_else(pinned, hidden)
    title = say("Session {name}", name=called)
    if damage:
        title = damaged_line(path, damage)
        items.pop(1)
    if damage == UNREADABLE:
        items.pop(0)
    choice = await app.run_dialog_async(Picker(items=items, title=title))
    match choice:
        case "resume":
            return await _resumed(app, path, there)
        case "rename":
            if title := await _new_title(app, called):
                await _rename(app, path, name, title, url)
        case "pinned" | "hidden":
            on = not (pinned if choice == "pinned" else hidden)
            await _mark(app, names, {choice: on})
        case "delete":
            await _delete(app, name, names, url)
    return None


async def _mark(
    app: App, names: tuple[str, ...], changes: dict[str, bool], url: str = ""
) -> None:
    """Pin the session ``names``, one team, or put it away: for every KT of this computer,
    or for the user whom the server at ``url`` knows."""
    why = None
    try:
        if url:
            why = await mark_session(url, names, changes)
        else:
            await asyncio.to_thread(mark_sessions, names, changes)
    except (OSError, KTError) as exc:
        why = reason_of(exc)
    if why:
        app.notify(say("not saved: {why}", why=one_line(why, 90)), "error")


def _what_else(pinned: bool, hidden: bool) -> list[dict]:
    return [
        {"label": say("resume"), "value": "resume"},
        {"label": say("rename"), "value": "rename"},
        {"label": say("unpin" if pinned else "pin"), "value": "pinned"},
        {"label": say("unhide" if hidden else "hide"), "value": "hidden"},
        {"label": say("delete"), "value": "delete", "tone": "error"},
        {"label": say("‹ back"), "value": "back"},
    ]


async def _new_title(app: App, called: str) -> str:
    question = say("New title for {name}", name=called)
    return str(await app.run_dialog_async(Prompt(question=question)) or "").strip()


async def _saved_there(
    app: App, url: str, row: saved_there.Row, more: bool
) -> tuple[str, str] | None:
    """:func:`_saved` for a session that the server at ``url`` lists, which does it all."""
    name, called = str(row["name"]), saved_there.called(row)
    choice = "resume"
    if more:
        title = say("Session {name}", name=called)
        items = _what_else(row["pinned"], row["hidden"])
        choice = await app.run_dialog_async(Picker(items=items, title=title))
    match choice:
        case "resume":
            app.notify(say("the server starts it…"), "info")
            session, why = await saved_there.resume(url, row)
            if session:
                return ("attach", f"{url}{SEP}{session}")
            said = say("not started: {why}", why=reason_line(why))
            app.notify(said, "warning", ttl=WHY_SECONDS)
        case "rename":
            if title := await _new_title(app, called):
                await _rename(app, "", name, title, url)
        case "pinned" | "hidden":
            await _mark(app, saved_there.names_of(row), {choice: not row[choice]}, url)
        case "delete":
            about = await saved_there.deletion_of(url, name)
            desks = int((about or {}).get("desks") or 0)
            chosen = await _sure_to_delete(app, called, about, desks)
            if chosen not in ("keep", "all"):
                return None
            error, _ = await _delete_now(name, (name,), url, chosen == "all")
            if error:
                app.notify(say("not deleted: {why}", why=one_line(error, 90)), "error")
            else:
                app.notify(say("deleted {name}", name=called), "success")
    return None


async def _resumed(app: App, path: str, there: str = "") -> tuple[str, str] | None:
    """The answer that goes on with ``path``, in the server that runs it (``there``) or
    here; None when another terminal has it open."""
    if there:
        return ("attach", there)
    if why := await asyncio.to_thread(why_not_here, path):
        app.notify(why, "warning", ttl=WHY_SECONDS)
        return None
    return ("resume", path)


async def _rename(app: App, path: str, name: str, title: str, url: str) -> None:
    if url:
        if error := await rename_session(url, name, title):
            app.notify(say("not saved: {why}", why=one_line(error, 90)), "error")
            return
    else:
        store = await asyncio.to_thread(SessionStore, path)
        try:
            await set_title(store, title)
            await reindex(store)
        finally:
            await asyncio.to_thread(store.close, update_status=False)
    app.notify(say("renamed: {title}", title=title), "success")


def _describe(names: tuple[str, ...]) -> tuple[dict | None, set[str]]:
    """What deleting the sessions ``names``, one team, concerns, and their ids (blocking)."""
    found = [about for name in names if (about := describe_deletion(name))]
    ids = {one for name in names for one in session_ids(session_targets_of(name))}
    if not found:
        return None, ids
    nodes = dict.fromkeys(node for about in found for node in about["nodes"])
    return {
        "node": ", ".join(nodes),
        "shown_elsewhere": any(about["shown_elsewhere"] for about in found),
        **{key: sum(a[key] for a in found) for key in ("files", "bytes", "pearls")},
    }, ids


async def _delete(
    app: App, name: str, names: tuple[str, ...] = (), url: str = ""
) -> None:
    """Delete a session once confirmed; its pictures and other files only when chosen.

    ``names`` are the sessions of its team, ``url`` the server that runs it.
    """
    names = names or (name,)
    about, sessions = await asyncio.to_thread(_describe, names)
    desks = await count_desks(sessions) if about else 0
    choice = await _sure_to_delete(app, name, about, desks)
    if choice in ("keep", "all"):
        error, stay = await _delete_now(name, names, url, choice == "all")
        if error:
            app.notify(say("not deleted: {why}", why=one_line(error, 90)), "error")
            return
        told = [say("deleted {name}", name=name)]
        if stay:
            told.append(say("its files stay"))
        if choice == "all" and await delete_desks_of(sessions):
            told.append(say("a desktop could not be deleted"))
        app.notify("; ".join(told), "success")


async def _sure_to_delete(
    app: App, name: str, about: dict | None, desks: int
) -> str | None:
    """``keep`` or ``all`` when the session is to be deleted, without or with its other
    files and its ``desks``."""
    if about is None:
        app.notify(say("{name} is not there any more", name=name), "warning")
        return None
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
    if desks:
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
    return await app.run_dialog_async(
        Card(title=title, body=body, actions=actions, default="back")
    )


async def _delete_now(
    name: str, names: tuple[str, ...], url: str, artifacts: bool
) -> tuple[str, bool]:
    """Why the session was not deleted, "" when it was, and whether files of it stay."""
    if url:
        return await delete_session(url, name, artifacts=artifacts) or "", False
    stay = False
    for one in names:
        try:
            done = await asyncio.to_thread(delete_saved, one, artifacts=artifacts)
        except (OSError, KTError) as exc:
            return reason_of(exc), stay
        stay = stay or done.artifacts == "kept"
    await asyncio.to_thread(forget_marks, names)
    return "", stay


async def _running(app: App, value: str, name: str) -> str | None:
    """Attach / stop for the running session ``name`` (``value``: ``url|session_id``); None
    goes back to the list."""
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
        return value
    if choice == "stop":
        sure = not await someone_works(url, session_id) or await app.run_dialog_async(
            Confirm(
                question=say(
                    "A creature is still working. Stop {session_id}? It stays saved.",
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
    return None


async def _opened(app: App | None) -> App:
    """The terminal, or ``app``, started in the theme ktui has."""
    await asyncio.to_thread(ground.ask)
    app = app or App(mode="inline", interrupt="event")
    app.start()
    tell(app)
    paint(app, KtuiConfig.load().theme)
    return app


async def _until_ctrl_c(app: App, work: Coroutine[Any, Any, Any]) -> Any:
    """What ``work`` returns; None when ctrl+c ends it."""
    task = asyncio.ensure_future(work)
    loop = asyncio.get_running_loop()

    def left(_event: Any) -> None:
        loop.call_soon_threadsafe(task.cancel)

    app.on("interrupt")(left)
    try:
        await asyncio.wait([task])
    finally:
        app.off(left)
        task.cancel()
    return None if task.cancelled() else task.result()


async def launch(
    url: str | None = None, app: App | None = None
) -> tuple[str, str] | None:
    """Runs the launcher in the terminal (inline; ``app``: another one) until something is
    chosen. ``url`` is a server that the user named: it may ask who comes first."""
    why = await sign_in(url, app) if url else ""
    if why is None:
        return None
    running, runnables = await asyncio.gather(
        running_everywhere(url), asyncio.to_thread(_runnable_items)
    )
    app = await _opened(app)
    if why:
        app.notify(why, "warning", ttl=WHY_SECONDS)
    try:
        return await _until_ctrl_c(app, _chosen(app, url, running, runnables))
    finally:
        app.stop()


async def _searched(
    app: App,
    running: list[dict],
    recent: list[SavedEntry],
    runnables: list[dict],
    where: str,
    look: Look,
    section: str,
) -> tuple[str, bool] | None:
    """The answer of :func:`_picker` over the three; what is typed is also looked for, by
    ``look``, in what was said in the ``recent`` sessions, which are ``where``. The list opens
    at its group ``section``."""
    title, loop = say("Go on, or start something new"), asyncio.get_running_loop()
    nodes: list[Node] = []

    def listed() -> list[dict]:
        return _in_order(running, search.entries, where, runnables)

    def changed() -> None:
        told = " · ".join(filter(None, (title, search.still)))
        nodes[0].update(items=listed(), title=told)

    def opened(node: Node) -> None:
        nodes.append(node)

        @app.on("change", node)
        def typed(event: Event) -> None:
            loop.call_soon_threadsafe(search.typed, str(event.value["filter"] or ""))

    search = SaidSearch(look, changed)
    search.rows = recent
    try:
        return await _picker(app, listed(), title, opened, section)
    finally:
        search.close()


async def _chosen(
    app: App, url: str | None, running: list[dict], runnables: list[dict]
) -> tuple[str, str] | None:
    """The list, until something of it is chosen; see :func:`launch`."""
    section = ""
    lists = bool(url)
    while True:
        attachable = [{**i, "more": say("stop")} for i in _running_items(running)]
        served = await saved_there.rows_of(url) if lists else None
        lists = served is not None
        if served is None:
            where, look = "saved", said_in(session_dir())
            recent = await asyncio.to_thread(recent_sessions)
        else:
            where, look = "there", saved_there.said_at(url)
            recent = [saved_there.entry_of(row) for row in served]
        items = _in_order(attachable, recent, where, runnables)
        if not items:
            return ("install", STARTER)
        picked = await _searched(
            app, attachable, recent, runnables, where, look, section
        )
        if picked is None:
            return None
        chosen, more = picked
        verb, _, value = chosen.partition(":")
        if verb == "run" or (verb == "attach" and not more):
            return (verb, value)
        entry = next(i for i in items if i["value"] == chosen)
        called, section = entry["label"], entry["group"]
        if verb == "attach":
            if await _running(app, value, called):
                return (verb, value)
        elif verb == "there":
            row = next(one for one in served or () if one["name"] == value)
            if (resumed := await _saved_there(app, url, row, more)) is not None:
                return resumed
        elif (resumed := await _saved(app, value, called, running, more)) is not None:
            return resumed
        if running:
            running = await running_everywhere(url)


async def pick_running(
    url: str, sessions: list[dict], app: App | None = None
) -> tuple[str, str] | None:
    """One of ``sessions`` as its server and id, or None; ``url`` is the server named first."""
    app = await _opened(app)
    title = say("Attach · {url}", url=url)
    try:
        picked = await _until_ctrl_c(app, _picker(app, _running_items(sessions), title))
    finally:
        app.stop()
    if not picked:
        return None
    at, _, session_id = picked[0].partition(":")[2].rpartition(SEP)
    return at, session_id
