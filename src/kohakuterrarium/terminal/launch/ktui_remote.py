"""``kt attach``: ktui on a session that runs in a KT server (``kt serve`` / ``kt web``).

The server is ``--url``, else ``KT_SERVER_URL``, else the one ``kt serve`` recorded in
``~/.kohakuterrarium/run/web.json``, else ``http://127.0.0.1:8001``; the other servers of
this user on this machine are looked at too when none was named. A session is named by its
id or title. Without one the running sessions are listed to pick from (one is taken
directly). Leaving ktui detaches: the session keeps running in the server.
"""

import asyncio
import shutil
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from functools import partial

from kohakuterrarium.terminal.ktui.settings.remembered import KtuiConfig
from kohakuterrarium.terminal.ktui.given import tell_given
from kohakuterrarium.terminal.ktui.start.launcher import pick_running
from kohakuterrarium.terminal.ktui.asked.elsewhere import Next
from kohakuterrarium.terminal.ktui.asked.managers import Managers
from kohakuterrarium.terminal.ktui.notices import LINK, UNTIL_REPLACED, tell_about
from kohakuterrarium.terminal.ktui.remote.session import RemoteError, RemoteSession
from kohakuterrarium.terminal.ktui.remote.errors import NotRunning
from kohakuterrarium.terminal.ktui.remote.proxies import RemoteCreature
from kohakuterrarium.terminal.ktui.remote.server_login import (
    WHY_SECONDS,
    newly_kept,
    sign_in,
)
from kohakuterrarium.terminal.ktui.remote.servers import (
    forget,
    kept_servers,
    reach_servers,
    running_everywhere,
    server_url,
)
from kohakuterrarium.terminal.ktui.start.sessions import saved_name
from kohakuterrarium.terminal.ktui.shell.shell import Entry, KtuiShell
from kohakuterrarium.terminal.ktui.words import say
from kohakuterrarium.llm.scripted_server import require_scripted_server
from kohakuterrarium.terrarium.creature.naming import as_member, root_id
from kohakuterrarium.terminal.launch.ktui_support import (
    keep_full_screen,
    ktui_unavailable,
    take_full_screen,
)
from kohakuterrarium.utils.console import is_terminal
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.switches import RENDERER

logger = get_logger(__name__)

# how long leaving waits until the server has what was typed last
LEAVE_SECONDS = 3.0
# how long it is said how to go back to the session before
BACK_SECONDS = 8.0


async def attach_ktui(
    url: str,
    session_id: str,
    creature: str | None = None,
    renderer: str | None = None,
    first: str = "",
) -> int:
    """Runs ktui on ``session_id`` until the user leaves; the session stays in the server.

    A creature that went on in another session leads there. ``first``: the
    command it begins with.
    """
    following: Next | None = Next(session_id, creature or "")
    jumped = False
    while following:
        code, left, following = await _attach_once(
            url, following, renderer, jumped, "" if jumped else first
        )
        jumped = True
    if code == 0:
        print(f"\n{left}")
    return code


async def _attach_once(
    url: str,
    here: Next,
    renderer: str | None,
    jumped: bool,
    first: str,
) -> tuple[int, str, Next | None]:
    """One session: the exit code, what is said on leaving it, and where to go on.
    ``jumped``: from another session, shown before."""
    session_id, creature = here.session_id, here.creature
    config = KtuiConfig.load()
    config.speak()
    renderer = renderer or RENDERER.read()
    if renderer:
        config.renderer = renderer
        config.normalized()
    session = RemoteSession(url, session_id)
    try:
        with _saying(say("connecting to {url}…", url=url)):
            await session.open()
    except RemoteError as exc:
        await session.close()
        said = say(
            "cannot attach to {session_id} at {url}: {why}",
            session_id=session_id,
            url=url,
            why=exc,
        )
        print(said, file=sys.stderr)
        if isinstance(exc, NotRunning) and exc.away is None:
            print(_saved_note(session_id), end="", file=sys.stderr)
        return 1, "", None
    creatures = list(session.creatures.values())
    focus = next((c for c in creatures if creature in (c.name, c.creature_id)), None)
    if focus is None:
        if creature:
            names = ", ".join(c.name for c in creatures)
            said = say(
                "no creature {name} in {session_id} ({names})",
                name=repr(creature),
                session_id=session_id,
                names=names,
            )
            print(said, file=sys.stderr)
            await session.close()
            return 1, "", None
        # a server that does not mark the one to begin with is asked by the same rule
        lead = root_id(as_member(c) for c in creatures)
        focus = next(
            (c for c in creatures if c.is_root),
            next((c for c in creatures if c.creature_id == lead), creatures[0]),
        )

    full_screen = take_full_screen() and config.renderer == "hybrid"
    shell = KtuiShell(
        session.engine, focus.creature_id, config, full_screen=full_screen
    )
    shell.draft = here.draft
    drive_id = here.question.removeprefix("drive:")
    if drive_id == here.question:
        shell.interactions.wanted = here.question
    shell.follows_another = jumped
    if (before := here.came_from) and before.session_id not in session.ids:
        shell.came_from = before
        said = say("ctrl+k leads back to {name}", name=before.called)
        shell.app.notify(said, "info", ttl=BACK_SECONDS)
    for c in [focus, *(c for c in creatures if c is not focus)]:
        shell.attach(c)
    show_in(shell, session)
    if kept := newly_kept(url, above=shell.mode != "fullscreen"):
        shell.app.notify(kept, "info", ttl=WHY_SECONDS)
    shell.chrome.capture()
    link = asyncio.get_running_loop().create_task(session.run())
    asked = asyncio.create_task(Managers(shell, session).follow())
    if first:
        shell.spawn(_begin_with(shell, first))
    if drive_id != here.question:
        shell.spawn(shell.elsewhere.show_drive(drive_id))
    try:
        await shell.run()
    finally:
        shell.chrome.release()
        there = session.connected
        await _finish(session)
        link.cancel()
        asked.cancel()
        await session.close()
    if shell.next_attach:
        keep_full_screen(shell.mode == "fullscreen")
        if shell.mode != "fullscreen":
            print()
    left = shell.stopped or attach_note(url, session.session_id, there=there)
    return 0, left, shell.next_attach


async def _begin_with(shell: KtuiShell, command: str) -> None:
    await shell.mounted.wait()
    await shell.command(command)


@contextmanager
def _saying(text: str) -> Iterator[None]:
    """Shows ``text`` in the terminal while something is waited for."""
    out = sys.stderr
    if not is_terminal(out):
        yield
        return
    columns = shutil.get_terminal_size().columns
    # a sign of Chinese or Japanese is two columns wide
    out.write(text[: columns // 2 - 1])
    out.flush()
    try:
        yield
    finally:
        out.write(f"\r{' ' * (columns - 1)}\r")
        out.flush()


async def _finish(session: RemoteSession) -> None:
    """The server gets what was typed last; what it is not known to have is said."""
    with _saying(say("sending what you typed…") if len(session.outbox) else ""):
        left = await session.finish(LEAVE_SECONDS)
    if left:
        print(say("The server may not have what you typed last:"), file=sys.stderr)
        print(*(f"  {text}" for text in left), sep="\n", file=sys.stderr)


def show_in(shell: KtuiShell, session: RemoteSession) -> None:
    """What the server says of the session is drawn in ``shell``."""
    session.on_state = lambda level, text: shell.app.notify(text, level)
    session.on_link = lambda level, text: tell_link(shell, level, text)
    session.node.on_change = shell.refresh
    session.on_refused = shell.give_back
    session.on_given = partial(tell_given, shell, session)
    session.on_connect = lambda: draw(session, shell)
    session.on_join = lambda creature: draw_newcomer(session, shell, creature)


def tell_link(shell: KtuiShell, level: str, text: str) -> None:
    """What the line says stays on screen until it says something else; no text: nothing."""
    if not text:
        ttl = 0.0
    else:
        ttl = 3.0 if level == "success" else UNTIL_REPLACED
    tell_about(shell.app, LINK, text, level, ttl)


async def draw(session: RemoteSession, shell: KtuiShell) -> None:
    """Every transcript as the server's history has it, when the link is up (again)."""
    await shell.mounted.wait()
    again = False
    entries = list(shell.entries.values())
    read = [asyncio.ensure_future(session.history(e.creature)) for e in entries]
    try:
        for entry, events in zip(entries, read):
            anew = await _draw_one(shell, entry, await events)
            again |= anew and entry is shell.focused
    finally:
        for events in read:
            events.cancel()
    await asyncio.gather(*(tab.read() for tab in shell.chrome.channels.values()))
    if again:
        shell.splits.tell_again()
    shell.refresh()


async def draw_newcomer(
    session: RemoteSession, shell: KtuiShell, creature: RemoteCreature
) -> None:
    """The conversation of a creature that joined the session while the link is up."""
    await shell.mounted.wait()
    shell.sync_creatures()
    if (entry := shell.entries.get(creature.creature_id)) is not None:
        await _draw_one(shell, entry, await session.history(creature))
        shell.refresh()


async def _draw_one(shell: KtuiShell, entry: Entry, events: list[dict]) -> bool:
    """Whether the whole transcript was drawn anew. What stands there stays when the
    history could not be read: it is newer than what was read before."""
    held = entry.agent.session_store
    if not held.current and entry.view.drawn.said:
        return False
    live = held.live
    anew = await entry.output.on_rejoin(events)
    await entry.output.catch_up(live.get("text") or "")
    entry.agent.shown_up_to = live.get("position") or 0
    if anew:
        shell.tell_config_notes(entry)
    if entry.agent.processing:
        if not entry.view.processing:
            await entry.output.on_processing_start()
    elif entry.agent.absence is not None:
        entry.output.on_away()
    elif entry.view.processing or entry.view.turn_open:
        await entry.output.on_processing_end()
    return anew


def attach_note(url: str, session_id: str, *, there: bool = True) -> str:
    """What is said on leaving a session in a server: the command that attaches again.
    Not ``there``: the server did not answer at the end."""
    # the server a bare ``kt attach`` finds needs no --url
    where = "" if server_url() == url else f" --url {url}"
    stays = "Detached; {session_id} keeps running at {url}. Back to it:"
    gone = "Detached; KT at {url} does not answer. Once it runs again:"
    said = say(stays if there else gone, session_id=session_id, url=url)
    return f"{said}\n  kt attach {session_id}{where}"


def _saved_note(session_id: str) -> str:
    """How a session that does not run is resumed, when it is saved here; else ""."""
    if saved_name(session_id) != session_id:
        return ""
    said = say("It is saved. To resume it:")
    return f"{said}\n  kt resume {session_id}\n"


def _called(session: str, sessions: list[dict]) -> list[dict]:
    """Those of the running ``sessions`` with this id or file name, else with this title."""
    if found := [s for s in sessions if session in (s["session_id"], s["saved_name"])]:
        return found
    wanted = session.strip().casefold()
    return [
        one
        for one in sessions
        if wanted in (str(one.get(key) or "").casefold() for key in ("shown", "name"))
    ]


def _not_running(url: str | None, session: str) -> tuple[str, str]:
    """The server to ask why ``session`` does not run, and its id where it is saved here."""
    found = [] if url else reach_servers()[0]
    found.sort(key=lambda one: not one.has_machines)
    return found[0].url if found else server_url(url), saved_name(session) or session


async def _choose(url: str | None, session: str | None) -> tuple[str, str] | None:
    """The server and the id of the session that is meant; None when there is none."""
    base = server_url(url)
    asks = is_terminal(sys.stdin) and is_terminal(sys.stdout)
    with _saying(say("connecting to {url}…", url=base)):
        why = await sign_in(base, ask=False)
    if why and asks:
        why = await sign_in(base)
    if why is None:
        return None
    with _saying(say("connecting to {url}…", url=base)):
        sessions = await running_everywhere(url)
    if why and not sessions:
        print(why, file=sys.stderr)
        return None
    if session:
        sessions = _called(session, sessions)
        if not sessions:
            return await asyncio.to_thread(_not_running, url, session)
    else:
        sessions = [one for one in sessions if not one.get("kept")]
    if not sessions:
        said = say("no running sessions at {url} (start one in its web page)", url=base)
        print(said, file=sys.stderr)
        return None
    if len(sessions) == 1:
        return sessions[0]["url"], str(sessions[0]["session_id"])
    return await pick_running(base, sessions)


def forget_cli(url: str | None) -> int:
    """``kt attach --forget``: forgets the sign-in kept for the server at ``url``; without
    one, for the only server that has one."""
    known = kept_servers()
    if url is None and len(known) != 1:
        said = say("whose sign-in? name the server with --url:") if known else ""
        lines = [said or say("no sign-in of a server is kept here"), *known]
        print("\n  ".join(lines), file=sys.stderr if known else sys.stdout)
        return 1 if known else 0
    server = server_url(url).rstrip("/") if url else known[0]
    if forget(server):
        print(say("the sign-in to {url} is forgotten here", url=server))
        return 0
    print(say("no sign-in to {url} is kept here", url=server), file=sys.stderr)
    return 1


def attach_cli(
    session_id: str | None,
    url: str | None = None,
    creature: str | None = None,
    renderer: str | None = None,
    first: str = "",
) -> int:
    if reason := ktui_unavailable():
        print(reason, file=sys.stderr)
        return 1

    async def main() -> int:
        if url:
            await asyncio.to_thread(require_scripted_server, server_url(url))
        chosen = await _choose(url, session_id)
        if not chosen:
            return 1
        await asyncio.to_thread(require_scripted_server, chosen[0])
        return await attach_ktui(*chosen, creature, renderer, first)

    try:
        return asyncio.run(main())
    except KeyboardInterrupt:
        return 130
