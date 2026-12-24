"""``kt attach``: ktui on a session that runs in a KT server (``kt serve`` / ``kt web``).

The server is ``--url``, else ``KT_SERVER_URL``, else the one ``kt serve`` recorded in
``~/.kohakuterrarium/run/web.json``, else ``http://127.0.0.1:8001``; the other servers of
this user on this machine are looked at too when none was named. A session is named by its
id or title. Without one the running sessions are listed to pick from (one is taken
directly). Leaving ktui detaches: the session keeps running in the server.
"""

import asyncio
import sys

from kohakuterrarium.builtins.ktui.config import KtuiConfig
from kohakuterrarium.builtins.ktui.launcher import pick_running
from kohakuterrarium.builtins.ktui.asked.managers import Managers
from kohakuterrarium.builtins.ktui.notices import LINK, UNTIL_REPLACED, tell_about
from kohakuterrarium.builtins.ktui.remote import RemoteError, RemoteSession
from kohakuterrarium.builtins.ktui.remote_errors import NotRunning
from kohakuterrarium.builtins.ktui.remote_proxies import RemoteCreature
from kohakuterrarium.builtins.ktui.servers import (
    reach_servers,
    running_everywhere,
    server_url,
)
from kohakuterrarium.builtins.ktui.sessions import saved_name
from kohakuterrarium.builtins.ktui.shell import Entry, KtuiShell
from kohakuterrarium.builtins.ktui.words import say
from kohakuterrarium.llm.scripted_server import require_scripted_server
from kohakuterrarium.terrarium.creature.naming import as_member, root_id
from kohakuterrarium.terrarium.engine.cli.ktui_support import (
    keep_full_screen,
    ktui_unavailable,
    take_full_screen,
)
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.switches import RENDERER

logger = get_logger(__name__)


async def attach_ktui(
    url: str,
    session_id: str,
    creature: str | None = None,
    renderer: str | None = None,
) -> int:
    """Runs ktui on ``session_id`` until the user leaves; the session stays in the server.

    A creature that went on in another session leads there.
    """
    following: tuple[str, str | None, str] | None = (session_id, creature, "")
    jumped = False
    while following:
        code, left, following = await _attach_once(url, *following, renderer, jumped)
        jumped = True
    if code == 0:
        print(f"\n{left}")
    return code


async def _attach_once(
    url: str,
    session_id: str,
    creature: str | None,
    draft: str,
    renderer: str | None,
    jumped: bool,
) -> tuple[int, str, tuple[str, str, str] | None]:
    """One session: the exit code, what is said on leaving it, and where to go on
    (session, creature, draft). ``jumped``: from another session, shown before."""
    config = KtuiConfig.load()
    config.speak()
    renderer = renderer or RENDERER.read()
    if renderer:
        config.renderer = renderer
        config.normalized()
    session = RemoteSession(url, session_id)
    try:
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
    shell.draft = draft
    shell.follows_another = jumped
    for c in [focus, *(c for c in creatures if c is not focus)]:
        shell.attach(c)
    show_in(shell, session)
    shell.chrome.capture()
    link = asyncio.get_running_loop().create_task(session.run())
    asked = asyncio.create_task(Managers(shell, session).follow())
    try:
        await shell.run()
    finally:
        shell.chrome.release()
        link.cancel()
        asked.cancel()
        await session.close()
    if shell.next_attach:
        keep_full_screen(shell.mode == "fullscreen")
        if shell.mode != "fullscreen":
            print()
    left = shell.stopped or attach_note(url, session.session_id)
    return 0, left, shell.next_attach


def show_in(shell: KtuiShell, session: RemoteSession) -> None:
    """What the server says of the session is drawn in ``shell``."""
    session.on_state = lambda level, text: shell.app.notify(text, level)
    session.on_link = lambda level, text: tell_link(shell, level, text)
    session.on_refused = shell.give_back
    session.on_connect = lambda: draw(session, shell)
    session.on_join = lambda creature: draw_newcomer(session, shell, creature)


def tell_link(shell: KtuiShell, level: str, text: str) -> None:
    """A lost connection stays on screen until it is told that there is one again."""
    ttl = 3.0 if level == "success" else UNTIL_REPLACED
    tell_about(shell.app, LINK, text, level, ttl)


async def draw(session: RemoteSession, shell: KtuiShell) -> None:
    """Every transcript as the server's history has it, when the link is up (again)."""
    await shell.mounted.wait()
    again = False
    for entry in list(shell.entries.values()):
        anew = await _draw_one(session, shell, entry)
        again |= anew and entry is shell.focused
    for tab in list(shell.chrome.channels.values()):
        await tab.read()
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
        await _draw_one(session, shell, entry)
        shell.refresh()


async def _draw_one(session: RemoteSession, shell: KtuiShell, entry: Entry) -> bool:
    """Whether the whole transcript was drawn anew."""
    anew = await entry.output.on_rejoin(await session.history(entry.creature))
    if anew:
        shell.tell_config_notes(entry)
    if entry.agent.processing and not entry.view.processing:
        await entry.output.on_processing_start()
    elif entry.view.processing and not entry.agent.processing:
        await entry.output.on_processing_end()
    return anew


def attach_note(url: str, session_id: str) -> str:
    """What is said on leaving a session in a server: the command that attaches again."""
    # the server a bare ``kt attach`` finds needs no --url
    where = "" if server_url() == url else f" --url {url}"
    said = say(
        "Detached; {session_id} keeps running at {url}. Back to it:",
        session_id=session_id,
        url=url,
    )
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
    return [s for s in sessions if str(s.get("name") or "").casefold() == wanted]


def _not_running(url: str | None, session: str) -> tuple[str, str]:
    """The server to ask why ``session`` does not run, and its id where it is saved here."""
    found = [] if url else reach_servers()[0]
    found.sort(key=lambda one: not one.has_machines)
    return found[0].url if found else server_url(url), saved_name(session) or session


async def _choose(url: str | None, session: str | None) -> tuple[str, str] | None:
    """The server and the id of the session that is meant; None when there is none."""
    base = server_url(url)
    sessions = await running_everywhere(url)
    if session:
        sessions = _called(session, sessions)
        if not sessions:
            return await asyncio.to_thread(_not_running, url, session)
    if not sessions:
        said = say(
            "no running sessions at {url} (start one with `kt serve start`)", url=base
        )
        print(said, file=sys.stderr)
        return None
    if len(sessions) == 1:
        return sessions[0]["url"], str(sessions[0]["session_id"])
    return await pick_running(base, sessions)


def attach_cli(
    session_id: str | None,
    url: str | None = None,
    creature: str | None = None,
    renderer: str | None = None,
) -> int:
    if reason := ktui_unavailable():
        print(reason, file=sys.stderr)
        return 1

    async def main() -> int:
        chosen = await _choose(url, session_id)
        if not chosen:
            return 1
        await asyncio.to_thread(require_scripted_server, chosen[0])
        return await attach_ktui(*chosen, creature, renderer)

    try:
        return asyncio.run(main())
    except KeyboardInterrupt:
        return 130
