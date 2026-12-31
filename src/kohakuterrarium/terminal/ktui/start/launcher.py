"""The launcher of ``kt``: one docked picker before any session starts, with a group column:

* **this project**: those of the next two that work in the project of the folder in which
  ``kt`` was started, as the page groups them; left out when there is none;
* **running**: sessions in the KT servers of this machine, or in the named one; enter
  attaches, → offers to stop it;
* **recent**: saved sessions, found by their title and by what was said in them; enter
  resumes, → offers to rename, pin, archive or delete it. Those of a named server are the ones
  it lists, and it does all of that;
* what can be started: creatures and terrariums;
* **archived sessions**: the saved ones that the user put away.
* **Recently deleted**: those that can still be brought back, when there are any.

ctrl+c leaves, as esc does.

:func:`launch` returns what was chosen as ``(verb, value)``: ``("attach", url|session_id)``,
``("resume", path)``, ``("run", ref)``, ``("install", spec)`` when there is nothing to start yet,
or None when cancelled. :func:`pick_running` is the running-sessions part alone, for
``kt attach``.
"""

import asyncio
from collections.abc import Callable, Coroutine, Iterable
from dataclasses import replace
from typing import Any

from kohakutui import App, Event
from kohakutui.ui import Confirm, Node, Picker

from kohakuterrarium.session.files import normalize_session_stem
from kohakuterrarium.session.machines.holder import HOST_NODE
from kohakuterrarium.studio.persistence.listed.in_project import (
    ProjectHere,
    project_of_saved,
)
from kohakuterrarium.studio.persistence.session_index.folding import (
    Place,
    place_of_row,
)
from kohakuterrarium.terminal.ktui.format import (
    one_line,
    said_line,
)
from kohakuterrarium.terminal.ktui.frame.look import paint
from kohakuterrarium.terminal.ktui.remote import saved as saved_there
from kohakuterrarium.terminal.ktui.remote.server_login import WHY_SECONDS, sign_in
from kohakuterrarium.terminal.ktui.remote.servers import (
    is_here,
    running_everywhere,
    someone_works,
    stop_session,
    to_decide_here,
)
from kohakuterrarium.terminal.ktui.said_search import (
    Look,
    SaidSearch,
    SavedEntry,
    said_in,
)
from kohakuterrarium.terminal.ktui.settings.remembered import KtuiConfig
from kohakuterrarium.terminal.ktui.start.deleted import TITLE, Deleted, show_deleted
from kohakuterrarium.terminal.ktui.start.saved_actions import (
    SEP,
    Asking,
    act_on_listed,
    act_on_saved,
)
from kohakuterrarium.terminal.ktui.start.sessions import (
    count_to_decide,
    recent_sessions,
    session_dir,
)
from kohakuterrarium.terminal.ktui.start.starting import runnables
from kohakuterrarium.terminal.ktui.words import many, say
from kohakuterrarium.terminal.ktui.words_of_the_engine import tell
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# the package with ready creatures, offered when nothing is installed
STARTER = "@kt-biome"


def _places(sessions: list[dict]) -> list[Place]:
    """Where those on this computer work, but for what Studio or a Gems keeps for itself."""
    ours = (s for s in sessions if is_here(s["url"]) and not s.get("kept"))
    return [place_of_row(s) for s in ours]


def _works_in(project: ProjectHere | None, session: dict) -> bool:
    return project is not None and is_here(session["url"]) and project.has(session)


def _once(
    saved: list[SavedEntry], running: list[dict], project: ProjectHere | None
) -> list[SavedEntry]:
    """``saved``, where one of the project that runs is not ``here``: it is there already."""
    ours = [s for s in running if _works_in(project, s)]
    names = {name for s in ours for name in (s["session_id"], s.get("saved_name"))}
    return [
        replace(
            e, here=e.here and names.isdisjoint(map(normalize_session_stem, e.files))
        )
        for e in saved
    ]


def _running_items(
    sessions: list[dict], project: ProjectHere | None = None
) -> list[dict]:
    """A line for each session, but for those that Studio or a Gems keeps for itself; first
    those of ``project``."""
    items, ours = [], []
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
        silent, away = s.get("last_known") or [], s.get("parts_away") or []
        late = [one for one in silent if one not in away]
        machines = s.get("machines") or [s.get("node_id") or HOST_NODE]
        there = [one for one in machines if one not in {HOST_NODE, *silent}]
        lost = say("{machine} is away", machine=", ".join(away)) if away else ""
        kept = say("{machine}: last known", machine=", ".join(late)) if late else ""
        where = say("on {machine}", machine=", ".join(there)) if there else ""
        asks = count_to_decide(s.get("to_decide") or 0)
        given = str(s.get("name") or "")
        called = one_line(s.get("shown") or given, 60)
        kind = given if given not in (called, names) else ""
        below = said_line(s.get("about"), 40)
        here = _works_in(project, s)
        state = say("running") if here else ""
        about = (state, asks, lost, kept, below, kind, names or "—", where)
        (ours if here else items).append(
            {
                "label": called or s["session_id"],
                "detail": one_line(" · ".join(filter(None, about)), 60),
                "value": f"attach:{s['url']}{SEP}{s['session_id']}",
                "words": s["session_id"],
                "group": say("this project" if here else "running"),
            }
        )
    return [*ours, *items]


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


def _recent_items(entries: list[SavedEntry], where: str, group: str) -> list[dict]:
    """``where`` they are: "saved" on this computer, or "there" on the named server."""
    return [
        {
            "label": e.name,
            "detail": " · ".join(p for p in (e.about, e.kind) if p),
            "value": f"{where}:{e.action}",
            "words": e.words,
            "group": say(group),
            "more": say("rename, pin, archive, delete"),
        }
        for e in entries
    ]


def _deleted_items(count: int) -> list[dict]:
    """The way to the ``count`` sessions that can be brought back."""
    if not count:
        return []
    said = many(count, "1 session", "{n} sessions")
    group = say("archived sessions")
    return [{"label": say(TITLE), "detail": said, "value": "deleted:", "group": group}]


def _in_order(
    running: list[dict],
    saved: list[SavedEntry],
    where: str,
    runnables: list[dict],
    deleted: Iterable[dict] = (),
) -> list[dict]:
    """The items of the list: first what works in the project of this folder, last the
    sessions put away and the ``deleted`` ones."""
    groups = {"this project": [], "recent": [], "archived sessions": []}
    for e in saved:
        shown = "this project" if e.here else "recent"
        groups["archived sessions" if e.apart else shown].append(e)
    here, recent, hidden = (
        _recent_items(entries, where, group) for group, entries in groups.items()
    )
    first = [i for i in running if i["group"] == say("this project")]
    others = running[len(first) :]
    return [*first, *here, *others, *recent, *runnables, *hidden, *deleted]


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
    deleted: list[dict],
) -> tuple[str, bool] | None:
    """The answer of :func:`_picker` over the three; what is typed is also looked for, by
    ``look``, in what was said in the ``recent`` sessions, which are ``where``. The list opens
    at its group ``section``."""
    title, loop = say("Go on, or start something new"), asyncio.get_running_loop()
    nodes: list[Node] = []

    def listed() -> list[dict]:
        return _in_order(running, search.entries, where, runnables, deleted)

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
    ui, section = Asking(app.run_dialog_async, app.notify), ""
    lists = bool(url)
    while True:
        served = project = None
        if lists:
            served, project = await asyncio.gather(
                saved_there.rows_of(url), saved_there.project_at(url)
            )
        lists = served is not None
        if served is None:
            where, look = "saved", said_in(session_dir())
            waits = await to_decide_here()
            recent, project = await asyncio.to_thread(
                recent_sessions, waits, _places(running)
            )
        else:
            where, look = "there", saved_there.said_at(url)
            recent = [
                replace(
                    saved_there.entry_of(row),
                    here=project is not None and project.has(row),
                )
                for row in served
            ]
        recent = _once(recent, running, project)
        attachable = [
            {**i, "more": say("stop")} for i in _running_items(running, project)
        ]
        there = url if served is not None and url else ""
        deleted = _deleted_items(len(await Deleted(there).rows()))
        items = _in_order(attachable, recent, where, runnables, deleted)
        if not items:
            return ("install", STARTER)
        picked = await _searched(
            app, attachable, recent, runnables, where, look, section, deleted
        )
        if picked is None:
            return None
        chosen, more = picked
        verb, _, value = chosen.partition(":")
        if verb == "run" or (verb == "attach" and not more):
            return (verb, value)
        if verb == "deleted":
            await show_deleted(ui, there)
            continue
        entry = next(i for i in items if i["value"] == chosen)
        called, section = entry["label"], entry["group"]
        if verb == "attach":
            if await _running(app, value, called):
                return (verb, value)
        elif verb == "there":
            row = next(one for one in served or () if one["name"] == value)
            if (resumed := await act_on_listed(ui, url, row, more)) is not None:
                return resumed
        elif (
            resumed := await act_on_saved(ui, value, called, running, more)
        ) is not None:
            return resumed
        if running:
            running = await running_everywhere(url)


async def pick_running(
    url: str, sessions: list[dict], app: App | None = None
) -> tuple[str, str] | None:
    """One of ``sessions`` as its server and id, or None; ``url`` is the server named first."""
    project = None
    if places := _places(sessions):
        project = await asyncio.to_thread(project_of_saved, session_dir(), places)
    app = await _opened(app)
    title = say("Attach · {url}", url=url)
    items = _running_items(sessions, project)
    try:
        picked = await _until_ctrl_c(app, _picker(app, items, title))
    finally:
        app.stop()
    if not picked:
        return None
    at, _, session_id = picked[0].partition(":")[2].rpartition(SEP)
    return at, session_id
