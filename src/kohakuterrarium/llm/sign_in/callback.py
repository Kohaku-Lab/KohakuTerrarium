"""The local address a browser comes back to after a sign-in."""

import asyncio
from collections.abc import Awaitable, Callable
from typing import Any, TypeVar
from urllib.parse import parse_qsl, urlsplit

from kohakuterrarium.llm.sign_in import page
from kohakuterrarium.llm.sign_in.failure import NoCallbackPort, SignInFailed
from kohakuterrarium.utils.network.listening import keep_listening
from kohakuterrarium.utils.network.staying import end_stays, stay

Login = TypeVar("Login")

READ_SECONDS = 5.0
# how long the browser may take to receive the page once the sign-in has ended
PAGE_SECONDS = 3.0


class Callback:
    """Receives the answer of one sign-in and tells the browser how it ended.

    ``ports`` are tried in order; 0 takes any free one. An answer without
    ``state`` belongs to another sign-in: it gets a page and changes nothing.
    The address answers for a while after the end, until the next sign-in begins.
    """

    def __init__(
        self,
        service: str,
        state: str,
        *,
        path: str = "/callback",
        host: str = "127.0.0.1",
        ports: tuple[int, ...] = (0,),
    ) -> None:
        self._service = service
        self._state = state
        self._path = path
        self._host = host
        self._ports = ports
        self._visits: set[asyncio.Task[Any]] = set()
        self._answering: set[asyncio.Task[Any]] = set()

    async def complete(
        self,
        show: Callable[[str], Awaitable[None]],
        exchange: Callable[[str, str], Awaitable[Login]],
        seconds: float,
        pasted: Awaitable[str] | None = None,
    ) -> Login:
        """Wait for the browser and return the login.

        ``show(redirect_uri)`` presents the sign-in page and ``exchange(code,
        redirect_uri)`` turns the answer into a login; the browser gets its page
        after that. ``pasted`` is the code when the person brings it. Raises ``NoCallbackPort`` before anything is shown,
        ``TimeoutError`` when nobody came back, and ``SignInFailed``.
        """
        loop = asyncio.get_running_loop()
        self._code: asyncio.Future[str] = loop.create_future()
        self._ended: asyncio.Future[Exception | None] = loop.create_future()
        server = await self._listen()
        try:
            port = server.sockets[0].getsockname()[1]
            redirect_uri = f"http://{self._host}:{port}{self._path}"
            await show(redirect_uri)
            try:
                code = await in_time(self._first(pasted), seconds)
            except SignInFailed as error:
                self._ended.set_result(error)
                raise
            try:
                login = await exchange(code, redirect_uri)
            except Exception as error:
                self._ended.set_result(error)
                raise
            self._ended.set_result(None)
            return login
        finally:
            await self._part(server)

    async def _first(self, pasted: Awaitable[str] | None) -> str:
        """The code from the browser or from the person, whoever is first."""
        ways = {self._code}
        if pasted is not None:
            ways.add(asyncio.ensure_future(pasted))
        done, _ = await asyncio.wait(ways, return_when=asyncio.FIRST_COMPLETED)
        return done.pop().result()

    async def _listen(self) -> asyncio.Server:
        keep_listening()
        await end_stays()
        for port in self._ports:
            try:
                return await asyncio.start_server(self._visit, "127.0.0.1", port)
            except OSError as error:
                taken = error
        raise NoCallbackPort(f"No port is free for the sign-in: {taken}") from taken

    async def _part(self, server: asyncio.Server) -> None:
        """Let the browser receive its page; without one, end every connection."""
        told = False
        try:
            if self._ended.done():
                if self._answering:
                    await asyncio.wait(self._answering, timeout=PAGE_SECONDS)
                told = True
        finally:
            if told:
                stay(lambda: self._close(server))
            else:
                rest = list(self._visits)
                self._close(server)
                await asyncio.gather(*rest, return_exceptions=True)

    def _close(self, server: asyncio.Server) -> None:
        server.close()
        for visit in list(self._visits):
            visit.cancel()

    async def _visit(
        self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        visit = asyncio.current_task()
        self._visits.add(visit)
        try:
            target, languages = await asyncio.wait_for(_request(reader), READ_SECONDS)
            status, body = await self._answer(target, languages)
            writer.write(_response(status, body))
            await writer.drain()
            writer.close()
            await writer.wait_closed()
        except (OSError, ValueError, asyncio.TimeoutError):
            pass
        finally:
            self._visits.discard(visit)
            self._answering.discard(visit)
            writer.close()

    async def _answer(self, target: str, languages: str) -> tuple[str, str]:
        address = urlsplit(target)
        if address.path != self._path:
            return "404 Not Found", ""
        values = dict(parse_qsl(address.query))
        # ChatGPT may append to the state; whoever sends all of it knows it.
        if not values.get("state", "").startswith(self._state):
            return "400 Bad Request", page.stale(self._service, languages)
        self._answering.add(asyncio.current_task())
        if not self._code.done():
            self._take(values)
        error = await asyncio.shield(self._ended)
        if error is None:
            return "200 OK", page.done(self._service, languages)
        return "400 Bad Request", page.failed(self._service, languages, error)

    def _take(self, values: dict[str, str]) -> None:
        try:
            self._code.set_result(_code_in(values, self._service))
        except SignInFailed as failed:
            self._code.set_exception(failed)


async def in_time(code: Awaitable[str], seconds: float) -> str:
    """``code``, or ``TimeoutError`` when nobody signed in within ``seconds``."""
    try:
        return await asyncio.wait_for(code, seconds)
    except asyncio.TimeoutError:
        raise TimeoutError(
            f"Nobody finished the sign-in within {seconds / 60:.0f} minutes"
        ) from None


def code_of_address(address: str, state: str, service: str) -> str:
    """The code in the address at which the browser ended, copied by the person.

    Raises ``ValueError`` when it is not where the sign-in with ``state`` ends, and
    ``SignInFailed`` when the page of ``service`` said no.
    """
    values = dict(parse_qsl(urlsplit(address.strip()).query))
    if not values.get("state", "").startswith(state):
        raise ValueError("This is not the address at which this sign-in ends")
    return _code_in(values, service)


def _code_in(values: dict[str, str], service: str) -> str:
    code = values.get("code", "")
    if "error" not in values and code:
        return code
    said = values.get("error_description") or values.get("error", "")
    if "entitlement" in said.lower():
        kind = "no_access"
    else:
        kind = "denied" if "error" in values else "no_code"
    raise SignInFailed(kind, said, service=service)


async def _request(reader: asyncio.StreamReader) -> tuple[str, str]:
    """The target of a GET request and its ``Accept-Language``."""
    method, target, _ = (await reader.readline()).decode("latin-1").split(" ", 2)
    languages = ""
    while line := (await reader.readline()).decode("latin-1").strip():
        name, _, value = line.partition(":")
        if name.lower() == "accept-language":
            languages = value
    return (target if method == "GET" else ""), languages


def _response(status: str, body: str) -> bytes:
    content = body.encode()
    headers = {
        **page.HEADERS,
        "Content-Length": str(len(content)),
        "Connection": "close",
    }
    lines = [f"HTTP/1.1 {status}", *(f"{k}: {v}" for k, v in headers.items()), "", ""]
    return "\r\n".join(lines).encode("latin-1") + content


__all__ = ["Callback", "code_of_address", "in_time"]
