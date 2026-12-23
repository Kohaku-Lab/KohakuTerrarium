"""``kt attach``: ktui on a session that runs in a KT server (``kt serve`` / ``kt web``).

The server is ``--url``, else ``KT_SERVER_URL``, else the one ``kt serve`` recorded in
``~/.kohakuterrarium/run/web.json``, else ``http://127.0.0.1:8001``. Without a session id
the running sessions are listed to pick from (one is taken directly). Leaving ktui detaches:
the session keeps running in the server.
"""

import asyncio
import os
import sys

from kohakuterrarium.builtins.ktui.config import KtuiConfig
from kohakuterrarium.builtins.ktui.launcher import pick_running
from kohakuterrarium.builtins.ktui.remote import RemoteError, RemoteSession
from kohakuterrarium.builtins.ktui.servers import running_sessions, server_url
from kohakuterrarium.builtins.ktui.shell import KtuiShell
from kohakuterrarium.llm.scripted_server import require_scripted_server
from kohakuterrarium.terrarium.engine.cli.ktui_support import (
    RENDERER_ENV,
    ktui_unavailable,
)
from kohakuterrarium.utils.logging import get_logger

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
        code, session_id, following = await _attach_once(
            url, *following, renderer, jumped
        )
        jumped = True
    if code == 0:
        print(f"\n{attach_note(url, session_id)}")
    return code


async def _attach_once(
    url: str,
    session_id: str,
    creature: str | None,
    draft: str,
    renderer: str | None,
    jumped: bool,
) -> tuple[int, str, tuple[str, str, str] | None]:
    """One session: the exit code, what it is called at the end, and where to go on
    (session, creature, draft). ``jumped``: from another session, shown before."""
    config = KtuiConfig.load()
    renderer = renderer or os.environ.get(RENDERER_ENV)
    if renderer:
        config.renderer = renderer
        config.normalized()
    session = RemoteSession(url, session_id)
    try:
        await session.open()
    except RemoteError as exc:
        await session.close()
        print(f"cannot attach to {session_id} at {url}: {exc}", file=sys.stderr)
        return 1, session_id, None
    creatures = list(session.creatures.values())
    focus = next((c for c in creatures if creature in (c.name, c.creature_id)), None)
    if focus is None:
        if creature:
            names = ", ".join(c.name for c in creatures)
            print(
                f"no creature {creature!r} in {session_id} ({names})", file=sys.stderr
            )
            await session.close()
            return 1, session_id, None
        focus = creatures[0]

    shell = KtuiShell(session.engine, focus.creature_id, config)
    shell.draft = draft
    shell.follows_another = jumped
    for c in [focus, *(c for c in creatures if c is not focus)]:
        shell.attach(c)
    session.on_state = lambda level, text: shell.app.notify(text, level)

    session.on_refused = shell.give_back
    session.on_connect = lambda: draw(session, shell)
    shell.chrome.capture()
    link = asyncio.get_running_loop().create_task(session.run())
    try:
        await shell.run()
    finally:
        shell.chrome.release()
        link.cancel()
        await session.close()
    if shell.next_attach and shell.mode != "fullscreen":
        print()
    return 0, session.session_id, shell.next_attach


async def draw(session: RemoteSession, shell: KtuiShell) -> None:
    """Every transcript as the server's history has it, when the link is up (again)."""
    await shell.mounted.wait()
    again = False
    for entry in list(shell.entries.values()):
        anew = await entry.output.on_rejoin(await session.history(entry.creature))
        if entry.agent.processing and not entry.view.processing:
            await entry.output.on_processing_start()
        elif entry.view.processing and not entry.agent.processing:
            await entry.output.on_processing_end()
        again |= anew and entry is shell.focused
    if again:
        shell.splits.tell_again()
    shell.refresh()


def attach_note(url: str, session_id: str) -> str:
    """What is said on leaving a session in a server: the command that attaches again."""
    # the server a bare ``kt attach`` finds needs no --url
    where = "" if server_url() == url else f" --url {url}"
    return (
        f"Detached; {session_id} keeps running at {url}. Back to it:\n"
        f"  kt attach {session_id}{where}"
    )


async def _choose(url: str, session_id: str | None) -> str | None:
    if session_id:
        return session_id
    sessions = await running_sessions(url)
    if not sessions:
        print(
            f"no running sessions at {url} (start one with `kt serve start`)",
            file=sys.stderr,
        )
        return None
    if len(sessions) == 1:
        return str(sessions[0]["session_id"])
    return await pick_running(url, sessions)


def attach_cli(
    session_id: str | None,
    url: str | None = None,
    creature: str | None = None,
    renderer: str | None = None,
) -> int:
    if reason := ktui_unavailable():
        print(reason, file=sys.stderr)
        return 1
    base = server_url(url)
    require_scripted_server(base)

    async def main() -> int:
        chosen = await _choose(base, session_id)
        if not chosen:
            return 1
        return await attach_ktui(base, chosen, creature, renderer)

    try:
        return asyncio.run(main())
    except KeyboardInterrupt:
        return 130
