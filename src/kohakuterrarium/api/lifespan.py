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
from kohakuterrarium.api.auth.worker_tokens import UnknownTokenError, WorkerTokens
from kohakuterrarium.api.boot_restore import restore_on_boot
from kohakuterrarium.api.deps import (
    _session_dir,
    node_of,
    open_shared,
    stop_shared,
    wake_shared,
)
from kohakuterrarium.api.first_list import FirstList
from kohakuterrarium.api.restore_setting import auto_resume_enabled
from kohakuterrarium.laboratory._internal.door import Door
from kohakuterrarium.laboratory._internal.host import HostEngine
from kohakuterrarium.laboratory.node.settings import load_settings, runs_separate
from kohakuterrarium.serving.loop_watchdog import LoopWatchdog
from kohakuterrarium.serving.process_metrics import get_aggregator
from kohakuterrarium.studio.persistence.session_index import (
    close_session_index,
    get_session_index_default,
)
from kohakuterrarium.utils import host_api
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.log_files import keep_log_folder_small
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.startup_trace import mark as mark_startup

WebSocketTransport = deferred(
    "kohakuterrarium.laboratory._internal.transport.ws:WebSocketTransport"
)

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
    # The first event of the first turn counts too.
    get_aggregator()
    parts.stops_with("session index", _read_index(Path(_session_dir())))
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

    app.state.first_list = first_list = FirstList()
    has_accounts = app.state.auth_config.multi_user_enabled
    app.state.scopes.loop = asyncio.get_running_loop()
    parts.stops_with("nodes of the accounts", app.state.scopes.evict_all_async)
    if not has_accounts:
        # Nothing is left to wait for once somebody needs the creatures.
        await open_shared(on_start=first_list.answered)
        parts.stops_with("node", stop_shared)
    if app.state.lab_mode == "lab-host":
        await _open_door(app, parts)
    mark_startup(
        "api_lifespan_ready",
        surface=os.environ.get("KT_STARTUP_SURFACE", "web"),
    )

    begun = asyncio.create_task(_begin_after(first_list)) if runs_separate() else None
    if begun is not None:
        parts.ends("start of the creatures", begun)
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
        parts.ends("accounts", await watch_accounts(account_changes(app)))
        if runs_separate() and (minutes := load_settings().idle_minutes):
            idle = end_idle_nodes(app.state.scopes, minutes * 60)
            parts.ends("idle nodes", asyncio.create_task(idle))
    await app.state.remote_access.reopen()
    for keeper in keepers.values():
        keeper.start(after=restore_task or begun)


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


async def _begin_after(first_list: FirstList) -> None:
    """Start the node process once it does not hold up the first page any more."""
    await first_list.wait()
    wake_shared()


async def _open_door(app: FastAPI, parts: _Parts) -> None:
    """Let workers connect at the laboratory address of the app."""
    tokens = WorkerTokens(app.state)

    async def host_of(token: str) -> HostEngine | None:
        try:
            user = await asyncio.to_thread(tokens.account_of, token)
        except UnknownTokenError:
            return None
        node = await asyncio.to_thread(node_of, app.state, user)
        return await node.open()

    host, port = parse_bind(app.state.lab_bind)
    app.state.lab_door = door = Door(WebSocketTransport(), host_of)
    await door.open(host, port)
    parts.stops_with("door", door.close)
    host_api.announce(port, host_api.LAB)
    parts.stops_with("announcement", lambda: host_api.withdraw(port))


def parse_bind(bind: str) -> tuple[str, int]:
    """Parse ``host:port`` into a tuple; ``port == 0`` selects ephemeral."""
    if ":" not in bind:
        raise ValueError(f"invalid lab bind {bind!r}; expected host:port")
    host, _, port_str = bind.rpartition(":")
    return host, int(port_str)


__all__ = ["lifespan", "parse_bind"]
