"""Loopback HTTP callback for the MCP SDK's browser OAuth flow."""

import asyncio
import os
import secrets
import socket
import threading
from contextlib import suppress
from typing import Any
from urllib.parse import parse_qs, urlsplit
from weakref import finalize

from kohakuterrarium.errors import MCPConfigError
from kohakuterrarium.mcp.sdk import signed_in
from kohakuterrarium.utils.browser_page import shown_in_browser
from kohakuterrarium.utils.network.listening import keep_listening
from kohakuterrarium.utils.network.staying import end_stays, stay
from kohakuterrarium.utils.timing.work_clock import waiting_for_person

_LOOPBACK = frozenset({"127.0.0.1", "::1", "localhost"})
_REQUEST_TIMEOUT = 5.0
_RESPONSE = (
    b"HTTP/1.1 200 OK\r\n"
    b"Cache-Control: no-store\r\n"
    b"Referrer-Policy: no-referrer\r\n"
    b"Connection: close\r\n\r\n"
    b"Return to KT."
)


def _saved_uri(uri: str) -> tuple[str, int, str]:
    """Validate a saved loopback callback URI and return host, port and path."""
    message = "OAuth callback URI must be loopback HTTP with a port and path"
    try:
        parts = urlsplit(uri)
        port = parts.port
    except ValueError:
        raise MCPConfigError(message) from None
    if (
        parts.scheme != "http"
        or parts.hostname not in _LOOPBACK
        or not port
        or parts.username is not None
        or parts.password is not None
        or parts.query
        or parts.fragment
        or not parts.path.startswith("/")
    ):
        raise MCPConfigError(message)
    return parts.hostname, port, parts.path


def _authorization(url: str) -> dict[str, list[str]]:
    """Validate an authorization URL and return its query parameters."""
    try:
        parts = urlsplit(url)
        _ = parts.port
    except ValueError:
        raise MCPConfigError("Invalid OAuth authorization URL") from None
    host = parts.hostname
    loopback = parts.scheme == "http" and host in _LOOPBACK
    if (
        not host
        or parts.username is not None
        or parts.password is not None
        or parts.fragment
        or not (parts.scheme == "https" or loopback)
    ):
        raise MCPConfigError("MCP OAuth requires HTTPS or loopback HTTP")
    try:
        return parse_qs(parts.query, max_num_fields=20)
    except ValueError:
        raise MCPConfigError("Invalid OAuth authorization URL") from None


def _has_code(result: asyncio.Future[tuple[str, str, str | None]]) -> bool:
    return result.done() and not result.cancelled() and result.exception() is None


class BrowserCallback:
    """Loopback redirect target for the MCP SDK's browser OAuth provider.

    With ``uri=None`` a fresh ``127.0.0.1`` port is reserved for client
    registration; a saved loopback callback URI is validated and reused.
    ``redirect`` opens the authorization URL and awaits a state-verified
    callback; ``wait`` returns the code and the state for the SDK. The page of a
    callback that was taken can be loaded again for a while, until the next sign-in.
    """

    def __init__(self, uri: str | None = None, *, timeout: float = 300.0):
        self.timeout = timeout
        self._reserved: socket.socket | None = None
        self._finalizer: finalize | None = None
        self._server: asyncio.Server | None = None
        self._result: asyncio.Future[tuple[str, str, str | None]] | None = None
        self._state: str | None = None
        self._clients: set[asyncio.StreamWriter] = set()
        self._tasks: set[asyncio.Task[None]] = set()
        if uri is None:
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            try:
                if os.name == "posix":
                    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                sock.bind(("127.0.0.1", 0))
            except BaseException:
                sock.close()
                raise
            self._reserved = sock
            self._finalizer = finalize(self, sock.close)
            host, port, path = "127.0.0.1", sock.getsockname()[1], "/callback"
        else:
            host, port, path = _saved_uri(uri)
        self._host = host
        self._port = port
        self._path = path
        netloc = f"[{host}]" if ":" in host else host
        self.uri = f"http://{netloc}:{port}{path}"

    async def _start_server(self) -> asyncio.Server:
        keep_listening()
        await end_stays()
        sock, self._reserved = self._reserved, None
        if sock is None:
            return await asyncio.start_server(self._receive, self._host, self._port)
        if self._finalizer is not None:
            self._finalizer.detach()
            self._finalizer = None
        try:
            return await asyncio.start_server(self._receive, sock=sock)
        except BaseException:
            sock.close()
            raise

    async def redirect(self, url: str) -> None:
        """Open the authorization URL and await its verified loopback callback."""
        params = _authorization(url)
        states = params.get("state", [])
        if (
            params.get("redirect_uri") != [self.uri]
            or len(states) != 1
            or not states[0]
        ):
            raise MCPConfigError("Invalid OAuth callback")
        if self._result is not None and not self._result.done():
            raise MCPConfigError("Browser authorization already in progress")
        loop = asyncio.get_running_loop()
        result = self._result = loop.create_future()
        self._state = states[0]
        try:
            self._server = await self._start_server()
            threading.Thread(
                target=self._open_browser, args=(url, loop, result), daemon=True
            ).start()
            with waiting_for_person():
                await asyncio.wait_for(result, self.timeout)
        except asyncio.TimeoutError:
            raise asyncio.TimeoutError(
                "Timed out waiting for browser authorization"
            ) from None
        finally:
            await self._cleanup(result)

    def _open_browser(
        self, url: str, loop: asyncio.AbstractEventLoop, result: asyncio.Future
    ) -> None:
        try:
            opened = shown_in_browser(url)
        except Exception:
            opened = False
        if not opened:

            def fail() -> None:
                if not result.done():
                    result.set_exception(MCPConfigError("No local browser available"))

            with suppress(RuntimeError):
                loop.call_soon_threadsafe(fail)

    async def _receive(
        self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        task = asyncio.current_task()
        if task is not None:
            self._tasks.add(task)
        self._clients.add(writer)
        try:
            result = self._result
            if result is None or self._state is None:
                return
            raw = await asyncio.wait_for(
                reader.readuntil(b"\r\n\r\n"), _REQUEST_TIMEOUT
            )
            request_line = raw.split(b"\r\n", 1)[0].decode("ascii")
            method, target, _ = request_line.split()
            path, _, query = target.partition("?")
            params = parse_qs(query, max_num_fields=20)
            states = params.get("state", [])
            if (
                method != "GET"
                or path != self._path
                or len(states) != 1
                or not secrets.compare_digest(states[0].encode(), self._state.encode())
                or (result.done() and not _has_code(result))
            ):
                return
            codes = params.get("code", [])
            if result.done():
                pass  # its page is loaded again
            elif "error" in params:
                result.set_exception(MCPConfigError("Authorization denied"))
            elif len(codes) != 1 or not codes[0]:
                return
            else:
                issuer = params.get("iss", [None])[0]
                result.set_result((codes[0], states[0], issuer))
            writer.write(_RESPONSE)
            await writer.drain()
        except (
            ValueError,
            OSError,
            asyncio.TimeoutError,
            asyncio.IncompleteReadError,
            asyncio.LimitOverrunError,
        ):
            return
        finally:
            if task is not None:
                self._tasks.discard(task)
            self._clients.discard(writer)
            writer.close()

    async def _cleanup(self, result: asyncio.Future) -> None:
        server, self._server = self._server, None
        if server is not None and _has_code(result):
            return stay(lambda: self._close(server))
        self._state = None
        if not result.done():
            result.cancel()
        tasks = list(self._tasks)
        self._close(server)
        if server is not None:
            await server.wait_closed()
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)

    def _close(self, server: asyncio.Server | None) -> None:
        for task in list(self._tasks):
            task.cancel()
        if server is not None:
            server.close()
        for writer in list(self._clients):
            writer.close()

    async def wait(self) -> Any:
        """What ``redirect`` captured, as the SDK takes it."""
        if self._result is None:
            raise MCPConfigError("No browser authorization in progress")
        return signed_in(*await asyncio.shield(self._result))
