"""What a server starts and stops: one path, with accounts or without, with workers or not."""

import asyncio
import os
import threading
from collections.abc import Awaitable, Callable
from contextlib import AsyncExitStack, asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI

from kohakuterrarium.api.account_mode import AccountMode
from kohakuterrarium.api.auth.db import ensure_migrated as ensure_auth_migrated
from kohakuterrarium.api.at_work import sessions_at_work
from kohakuterrarium.api.restore.boot import restore_on_boot
from kohakuterrarium.api.upkeep.old_deleted import keep_ending
from kohakuterrarium.api.deps import _session_dir, stop_shared
from kohakuterrarium.packages.libraries.state import is_wanting
from kohakuterrarium.packages.locations import differs_from_build
from kohakuterrarium.hosting.loop_watchdog import LoopWatchdog
from kohakuterrarium.hosting.process_metrics import get_aggregator
from kohakuterrarium.launcher.paths import package_releases_dir
from kohakuterrarium.session.own.seals import look_first
from kohakuterrarium.studio.persistence.kept_aside import bring_back_kept
from kohakuterrarium.studio.persistence.files.moved import follow_home
from kohakuterrarium.studio.persistence.session_index import (
    close_session_index,
    get_session_index_default,
)
from kohakuterrarium.studio.persistence.session_index.said.reader import SaidReader
from kohakuterrarium.studio.sessions.live.auto_resume import auto_resume_enabled
from kohakuterrarium.studio.setup import state as setup_state
from kohakuterrarium.utils.config_dir import speaks_from
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.log_files import keep_log_folder_small
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.process.startup_trace import mark as mark_startup

keep_looking = deferred("kohakuterrarium.packages.installed.newer:keep_looking")
go_on_with_installs = deferred("kohakuterrarium.studio.setup.installs:go_on")
close_installs = deferred("kohakuterrarium.studio.setup.installs:close")
end_attempts = deferred("kohakuterrarium.studio.setup.connect.kept:close")
bring_back = deferred("kohakuterrarium.packages.libraries.restore:bring_back")
renew_bundled = deferred("kohakuterrarium.packages.bundled:renew_bundled")
release_started = deferred("kohakuterrarium.launcher.keeping:release_started")
is_launcher_install = deferred("kohakuterrarium.launcher.migration:is_launcher_install")
follow_this_kt = deferred("kohakuterrarium.hosting.installs.follow:follow_this_kt")
leave_older_copies = deferred(
    "kohakuterrarium.hosting.installs.follow:leave_older_copies"
)
leave_older_runtimes = deferred(
    "kohakuterrarium.hosting.installs.follow:leave_older_runtimes"
)

logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Start the parts of a server in order, and stop them in the opposite order."""
    async with AsyncExitStack() as stack:
        await _start(app, _Parts(stack))
        yield


async def _end_setup() -> None:
    """Break off what setup does; the next start goes on with it or says so."""
    known = setup_state.load()
    if known.trying:
        await end_attempts()
    if known.asked:
        await close_installs()


class _Parts:
    """The parts that run; each is stopped, whatever happens to the others."""

    def __init__(self, stack: AsyncExitStack) -> None:
        self._stack = stack

    def stops_with(self, name: str, stop: Callable[[], Any]) -> None:
        """Call ``stop``, a function or a coroutine function, at the end."""

        async def guarded() -> None:
            try:
                result = stop()
                if isinstance(result, Awaitable):
                    await result
            except Exception:
                logger.exception("a part of the server did not stop", part=name)

        self._stack.push_async_callback(guarded)

    def ends(self, name: str, task: asyncio.Task) -> None:
        """Cancel ``task`` at the end, and wait for it."""

        async def cancel() -> None:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)

        self.stops_with(name, cancel)


async def _start(app: FastAPI, parts: _Parts) -> None:
    parts.stops_with("texts for others", speaks_from("server"))
    # The first event of the first turn counts too.
    get_aggregator()
    try:
        await asyncio.to_thread(follow_home)
    except Exception:  # A record that cannot be followed is no reason not to start.
        logger.exception("what KT kept was not followed to its new place")
    # Before the lists and the restored sessions read the files.
    try:
        await asyncio.to_thread(bring_back_kept)
    except Exception:
        logger.exception("what was kept aside of sessions was not looked at")
    # The sessions that are here now are those of this KT.
    await asyncio.to_thread(look_first)
    parts.stops_with("session index", _read_index(Path(_session_dir())))
    words = SaidReader(lambda: _is_busy(app))
    words.start()
    parts.stops_with("words of the sessions", words.stop)
    # Before a session that comes back uses them.
    if await asyncio.to_thread(differs_from_build):
        await asyncio.to_thread(renew_bundled)
    if is_wanting():
        # creatures that start meanwhile wait for it
        libraries = asyncio.create_task(asyncio.to_thread(bring_back))
        parts.ends("libraries of packages", libraries)
    parts.stops_with("installations", _end_setup)
    if setup_state.load().asked:
        going_on = asyncio.create_task(go_on_with_installs())
        parts.ends("installations that go on", going_on)
    parts.ends("newer packages", asyncio.create_task(keep_looking()))
    watchdog = LoopWatchdog()
    watchdog.start()
    parts.stops_with("watchdog", watchdog.stop)
    keep_log_folder_small()

    # Accounts can be turned on while the server runs, so the database is always there.
    try:
        ensure_auth_migrated()
    except Exception:  # pragma: no cover - startup failure path
        logger.exception("auth: schema migration failed at startup")
        raise

    mode: AccountMode = app.state.account_mode
    app.state.scopes.loop = asyncio.get_running_loop()
    parts.stops_with("nodes of the accounts", app.state.scopes.evict_all_async)
    parts.stops_with("node", stop_shared)
    await mode.open()
    parts.stops_with("machines", app.state.joining.stop)
    await app.state.joining.start()
    parts.stops_with("servers by SSH", app.state.ssh_servers.stop)
    await app.state.ssh_servers.start()
    mark_startup(
        "api_lifespan_ready",
        surface=os.environ.get("KT_STARTUP_SURFACE", "web"),
    )

    restore_task = None
    app.state.restore_outcomes = []
    keepers = {"gems": app.state.gem_keeper, "symbionts": app.state.symbiont_keeper}
    for name, keeper in keepers.items():
        parts.stops_with(name, keeper.stop)
    parts.stops_with("restore", mode.end_restore)
    parts.stops_with("notifications", app.state.push.stop)
    if auto_resume_enabled():
        restore_task = asyncio.create_task(restore_on_boot(app))
    app.state.restore_task = restore_task
    parts.stops_with("remote access", app.state.remote_access.shut_down)
    parts.stops_with("accounts", mode.stop)
    await mode.follow()
    await app.state.remote_access.reopen()
    for keeper in keepers.values():
        keeper.start(after=restore_task)
    await app.state.push.start()
    old = asyncio.create_task(keep_ending(app.state, lambda: _is_busy(app)))
    parts.ends("deleted conversations", old)
    parts.ends("new code", asyncio.create_task(app.state.new_code.follow()))
    # The server does not wait for the deletion of older releases, not at its end either.
    threading.Thread(
        target=_leave_older_releases, args=(app,), name="kt-old-releases", daemon=True
    ).start()


def _leave_older_releases(app: FastAPI) -> None:
    """Delete them once nothing remembers them any more."""
    managed = is_launcher_install()
    if managed:
        follow_this_kt()
    release_started()
    if managed:
        leave_older_runtimes()
    if package_releases_dir().is_dir():
        leave_older_copies()
    if (anew := getattr(app.state, "start_anew", None)) is not None:
        anew.get_ready()


async def _is_busy(app: FastAPI) -> bool:
    """Whether a creature works or somebody asks for something."""
    return app.state.asked.lately or await sessions_at_work(app.state)


def _read_index(session_dir: Path) -> Callable[[], Awaitable[None]]:
    """Begin to look at the saved sessions, which every list waits for; how to end it."""
    look = (
        asyncio.create_task(asyncio.to_thread(get_session_index_default, session_dir))
        if session_dir.is_dir()
        else None
    )

    async def end() -> None:
        await asyncio.to_thread(close_session_index)
        if look is not None:
            await asyncio.gather(look, return_exceptions=True)
            # The look may have opened the index just after it was closed.
            close_session_index()

    return end


__all__ = ["lifespan"]
