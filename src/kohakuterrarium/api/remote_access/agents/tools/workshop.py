"""The running tools of KT for agents, inside this server and behind the agents' door."""

import asyncio
import secrets
from typing import TYPE_CHECKING, Any

from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from kohakuterrarium.api._io_executor import run_in_io_executor
from kohakuterrarium.api.remote_access.agents.tools.folders import Folders
from kohakuterrarium.api.remote_access.ways.base import WayError
from kohakuterrarium.hosting.records import CALLER_SCOPE_KEY, SECRET_HEADER
from kohakuterrarium.mcp_server.config import GlobalToolsConfig
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.logging import get_logger

if TYPE_CHECKING:
    from kohakuterrarium.api.remote_access.agents.tools.extras import Extras

create_app = deferred("kohakuterrarium.api.mcp.tools:create_app")
misfit = deferred("kohakuterrarium.utils.install.trouble:misfit")

logger = get_logger(__name__)

# The door's own proof, and what the tools would read as facts about the way here.
_DROPPED = frozenset(
    {
        b"authorization",
        b"cookie",
        SECRET_HEADER.lower().encode(),
    }
)


class Workshop:
    """Starts with the first opened address and ends when agents are shut out."""

    def __init__(self, folders: Folders, extras: "Extras") -> None:
        self.folders = folders
        self._extras = extras
        self._secret = ""
        self._app: ASGIApp | None = None
        self._pool: Any = None
        self._task: asyncio.Task[None] | None = None
        self._stop = asyncio.Event()
        self._ready: asyncio.Future[None] | None = None

    async def start(self) -> None:
        """Return once the tools answer; the first of several addresses starts them."""
        if self._task is None or self._task.done():
            self._stop = asyncio.Event()
            self._ready = asyncio.get_running_loop().create_future()
            self._task = asyncio.create_task(self._live(self._ready))
        await asyncio.shield(self._ready)

    async def _live(self, ready: asyncio.Future[None]) -> None:
        """Hold the tools open; they start and end in one task."""
        try:
            self._secret = secrets.token_urlsafe(32)
            app = create_app(
                GlobalToolsConfig(name="KohakuTerrarium"),
                secret=self._secret,
                registry=self.folders.registry,
                more=self._extras,
            )
            async with app.router.lifespan_context(app):
                self._app, self._pool = app, app.state.workspace_pool
                ready.set_result(None)
                await self._stop.wait()
        except Exception as exc:
            logger.exception("The tools for agents ended")
            if not ready.done():
                said = await asyncio.to_thread(misfit, "mcp")
                unfit = WayError("library_unfit", said, said)
                ready.set_exception(unfit if said else exc)
        finally:
            self._app = self._pool = None

    async def stop(self) -> None:
        """End the tools with every command they run."""
        self._stop.set()
        if self._task is not None:
            await asyncio.gather(self._task, return_exceptions=True)
            self._task = None
        await self._extras.stop()

    async def remove_folder(self, name: str) -> None:
        """Take a folder off the list and end what runs in it."""
        if self._pool is not None and name in self.folders.registry.read():
            await self._pool.remove(name, force=True)
        else:
            await run_in_io_executor(self.folders.remove, name)

    async def end_agent(self, agent_id: str) -> None:
        """End the commands of an agent that was removed."""
        if self._pool is not None:
            await self._pool.end_caller(agent_id)

    async def serve(
        self, agent_id: str, scope: Scope, receive: Receive, send: Send
    ) -> None:
        """Answer one request of an agent that was let in."""
        if self._app is None:
            await JSONResponse({"error": "not_ready"}, 503)(scope, receive, send)
            return
        path = f"/mcp/{self._secret}"
        kept = [(k, v) for k, v in scope["headers"] if k.lower() not in _DROPPED]
        inner = {
            **scope,
            "path": path,
            "raw_path": path.encode(),
            "query_string": b"",
            "headers": kept,
            CALLER_SCOPE_KEY: agent_id,
        }
        await self._app(inner, receive, send)


__all__ = ["Workshop"]
