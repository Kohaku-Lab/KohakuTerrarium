"""The task that holds one connection to an MCP server open."""

import asyncio
from typing import Any

from kohakuterrarium.errors import MCPConfigError
from kohakuterrarium.mcp.connect.program import ProgramWords
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.logging import get_logger

leaf_exceptions = deferred("kohakuterrarium.mcp.diagnose:leaf_exceptions")

logger = get_logger(__name__)


def kinds_of(exc: BaseException | None) -> list[str]:
    """Exception type names of ``exc``'s root causes, safe to log."""
    return [type(e).__name__ for e in leaf_exceptions(exc)] if exc else []


class Connection:
    """Owns one MCP server's transport + session lifecycle on a single
    dedicated asyncio task.

    The MCP stdio / sse / streamable-http transports and ``ClientSession``
    are built on ``anyio`` task groups, whose cancel scopes are
    *task-bound*: the context-manager ``__aenter__`` and ``__aexit__``
    MUST run on the same task. The manager's ``connect()`` runs on one
    task (agent build) and ``disconnect()`` on another (the executor's
    tool task) — entering the CM on one and exiting on the other raises
    ``CancelledError``. This owner task enters the CMs, signals readiness,
    waits for a close request, then exits the CMs — every CM operation stays
    on ``self._task``. ``words`` is what the server writes, when it is a program.
    """

    def __init__(self, words: ProgramWords | None = None) -> None:
        self.words = words
        self.has_roots = False
        self.session: Any = None
        self.instructions: str = ""
        self.has_resources: bool = False
        self.error: BaseException | None = None
        self._ready = asyncio.Event()
        self._close = asyncio.Event()
        self._task: asyncio.Task[None] | None = None

    async def open(
        self, name: str, ctx: Any, client_session_cls: Any, **options: Any
    ) -> None:
        """Start the owner task and block until the connection is ready
        (or its open failed). Re-raises the open failure on the caller.
        ``options`` go to the session."""
        self.has_roots = options.get("list_roots_callback") is not None
        self._task = asyncio.create_task(
            self._run(name, ctx, client_session_cls, options)
        )
        await self._ready.wait()
        if self.error is not None:
            # The owner task already unwound anything it entered.
            raise self.error

    async def _run(
        self, name: str, ctx: Any, client_session_cls: Any, options: dict[str, Any]
    ) -> None:
        session: Any = None
        entered_ctx = False
        entered_session = False
        try:
            entered = await ctx.__aenter__()
            entered_ctx = True
            try:
                read_stream = entered[0]
                write_stream = entered[1]
            except (IndexError, TypeError) as e:
                raise MCPConfigError(
                    f"MCP server {name}: transport did not yield read/write streams"
                ) from e
            session = client_session_cls(read_stream, write_stream, **options)
            await session.__aenter__()
            entered_session = True
            init_result = await session.initialize()
            self.instructions = getattr(init_result, "instructions", None) or ""
            capabilities = getattr(init_result, "capabilities", None)
            self.has_resources = getattr(capabilities, "resources", None) is not None
            self.session = session
        except BaseException as e:  # noqa: BLE001 — surfaced via self.error
            self.error = e
            try:
                await self._unwind(
                    e,
                    session if entered_session else None,
                    ctx if entered_ctx else None,
                )
            finally:
                self._ready.set()
            return

        # Open succeeded — let the connect() caller proceed, then hold
        # the connection open until disconnect requests teardown.
        self._ready.set()
        try:
            await self._close.wait()
        except asyncio.CancelledError as e:
            # The event loop ends; a transport left open would keep it from that.
            await self._unwind(e, session, ctx)
            raise
        try:
            await session.__aexit__(None, None, None)
        except Exception as e:
            logger.debug("Failed to close MCP session", error=str(e), exc_info=True)
        try:
            await ctx.__aexit__(None, None, None)
        except Exception as e:
            logger.debug(
                "Failed to exit MCP transport context", error=str(e), exc_info=True
            )

    async def _unwind(self, error: BaseException, session: Any, ctx: Any) -> None:
        """Exit the session and transport this task entered before ``error``."""
        if session is not None:
            try:
                await session.__aexit__(type(error), error, error.__traceback__)
            except BaseException as e:  # noqa: BLE001 — teardown of a failed open
                logger.debug("MCP session unwind after open failure", cause=kinds_of(e))
        if ctx is not None:
            try:
                await ctx.__aexit__(type(error), error, error.__traceback__)
            except BaseException as e:  # noqa: BLE001 — teardown of a failed open
                logger.debug(
                    "MCP transport unwind after open failure", cause=kinds_of(e)
                )

    async def aclose(self) -> None:
        """Request teardown and wait for the owner task to finish it.

        Safe to call regardless of which task invokes it — the actual
        CM exit happens on ``self._task``. An open still in progress is
        cancelled. Idempotent.
        """
        self._close.set()
        task = self._task
        if task is None:
            return
        if not self._ready.is_set():
            task.cancel()
        await asyncio.wait({task})
        if not task.cancelled() and task.exception() is not None:
            logger.debug(
                "MCP connection owner task error", cause=kinds_of(task.exception())
            )
