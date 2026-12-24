"""What a server starts and stops: one path, with accounts or without, with workers or not."""

import asyncio
import os
from collections.abc import Awaitable, Callable
from contextlib import AsyncExitStack, asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI

from kohakuterrarium.api.auth.account_changes import account_changes, watch_accounts
from kohakuterrarium.api.auth.db import ensure_migrated as ensure_auth_migrated
from kohakuterrarium.api.auth.idle import end_idle_nodes
from kohakuterrarium.api.boot_restore import (
    restore_on_boot,
    settle_rows,
    take_over,
)
from kohakuterrarium.api.deps import (
    _session_dir,
    open_shared,
    stop_shared,
)
from kohakuterrarium.api.restore_setting import auto_resume_enabled
from kohakuterrarium.laboratory.node.settings import load_settings, runs_separate
from kohakuterrarium.packages.libraries.restore import bring_back
from kohakuterrarium.serving.loop_watchdog import LoopWatchdog
from kohakuterrarium.serving.process_metrics import get_aggregator
from kohakuterrarium.studio.persistence.moved import follow_home
from kohakuterrarium.studio.persistence.session_index import (
    close_session_index,
    get_session_index_default,
)
from kohakuterrarium.utils.config_dir import speaks_from
from kohakuterrarium.utils.log_files import keep_log_folder_small
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.startup_trace import mark as mark_startup

logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Start the parts of a server in order, and stop them in the opposite order."""
    async with AsyncExitStack() as stack:
        await _start(app, _Parts(stack))
        yield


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
    parts.stops_with("session index", _read_index(Path(_session_dir())))
    # creatures that start meanwhile wait for it
    libraries = asyncio.create_task(asyncio.to_thread(bring_back))
    parts.ends("libraries of packages", libraries)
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

    has_accounts = app.state.auth_config.multi_user_enabled
    app.state.scopes.loop = asyncio.get_running_loop()
    parts.stops_with("nodes of the accounts", app.state.scopes.evict_all_async)
    await asyncio.to_thread(settle_rows, app)
    if not has_accounts:
        await open_shared()
        parts.stops_with("node", stop_shared)
    parts.stops_with("machines", app.state.joining.stop)
    await app.state.joining.start()
    mark_startup(
        "api_lifespan_ready",
        surface=os.environ.get("KT_STARTUP_SURFACE", "web"),
    )

    restore_task = None
    app.state.restore_outcomes = []
    keepers = {"gems": app.state.gem_keeper, "symbionts": app.state.symbiont_keeper}
    for name, keeper in keepers.items():
        parts.stops_with(name, keeper.stop)
    if auto_resume_enabled():
        restore_task = asyncio.create_task(restore_on_boot(app))
        parts.ends("restore", restore_task)
    app.state.restore_task = restore_task
    parts.stops_with("remote access", app.state.remote_access.shut_down)
    if has_accounts:

        changes = account_changes(app)

        async def follow_accounts() -> None:
            await asyncio.to_thread(app.state.missing_admin.look)
            await take_over(app, changes.take_back())
            for keeper in keepers.values():
                keeper.look()

        watching = await watch_accounts(changes, follow_accounts)
        parts.ends("accounts", watching)
        if runs_separate() and (minutes := load_settings().idle_minutes):
            idle = end_idle_nodes(app.state.scopes, minutes * 60)
            parts.ends("idle nodes", asyncio.create_task(idle))
    await app.state.remote_access.reopen()
    for keeper in keepers.values():
        keeper.start(after=restore_task)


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
