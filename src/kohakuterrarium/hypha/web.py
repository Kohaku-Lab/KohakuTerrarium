"""Web requests that go out from the other computer, answered here."""

import asyncio
import ssl
from collections.abc import Iterable
from typing import Any

from kohakuterrarium.launcher.outside.trust import trusted
from kohakuterrarium.utils.deferred import deferred_module

httpcore = deferred_module("httpcore")
httpx = deferred_module("httpx")

CONNECT = "kohakuterrarium.hypha.there.streams:connect"
_PIECE = 64 * 1024


class _Bytes:
    """A connection that the other computer made, with TLS that ends here."""

    def __init__(self, stream: Any) -> None:
        self._stream = stream
        self._left = b""
        self._tls: ssl.SSLObject | None = None
        self._in, self._out = ssl.MemoryBIO(), ssl.MemoryBIO()

    async def _receive(self) -> bytes:
        """The next bytes that came, empty at the end."""
        try:
            while True:
                head, body = await self._stream.receive()
                if head.get("eof"):
                    return b""
                if body:
                    return body
        except EOFError:
            return b""

    async def _send(self, data: bytes) -> None:
        await self._stream.send({"data": True}, data)

    async def _secured(self, act: Any, *given: Any) -> Any:
        """Do a step of TLS, with the bytes it needs carried both ways."""
        while True:
            try:
                done = act(*given)
            except ssl.SSLWantReadError:
                done = None
                wants = True
            else:
                wants = False
            if out := self._out.read():
                await self._send(out)
            if not wants:
                return done
            if came := await self._receive():
                self._in.write(came)
            else:
                self._in.write_eof()

    async def start_tls(self, context: ssl.SSLContext, host: str | None) -> None:
        self._tls = context.wrap_bio(self._in, self._out, server_hostname=host)
        await self._secured(self._tls.do_handshake)

    async def read(self, most: int) -> bytes:
        if self._tls is None:
            data = self._left or await self._receive()
            self._left = data[most:]
            return data[:most]
        try:
            return await self._secured(self._tls.read, most)
        except (ssl.SSLZeroReturnError, ssl.SSLEOFError):
            return b""

    async def write(self, data: bytes) -> None:
        if self._tls is None:
            for at in range(0, len(data), _PIECE):
                await self._send(data[at : at + _PIECE])
        elif data:
            await self._secured(self._tls.write, data)

    async def close(self) -> None:
        await self._stream.close()


def _backend(hands: Any) -> Any:
    """What makes the connections of a client at the place of ``hands``."""

    class There(httpcore.AsyncNetworkStream):
        def __init__(self, bytes_: _Bytes) -> None:
            self._bytes = bytes_

        async def read(self, max_bytes: int, timeout: float | None = None) -> bytes:
            return await self._within(
                self._bytes.read(max_bytes), timeout, httpcore.ReadTimeout
            )

        async def write(self, buffer: bytes, timeout: float | None = None) -> None:
            await self._within(
                self._bytes.write(buffer), timeout, httpcore.WriteTimeout
            )

        async def start_tls(
            self,
            ssl_context: ssl.SSLContext,
            server_hostname: str | None = None,
            timeout: float | None = None,
        ) -> "There":
            try:
                await self._within(
                    self._bytes.start_tls(ssl_context, server_hostname),
                    timeout,
                    httpcore.ConnectTimeout,
                )
            except (ssl.SSLError, OSError) as error:
                raise httpcore.ConnectError(str(error)) from error
            return self

        async def aclose(self) -> None:
            await self._bytes.close()

        def get_extra_info(self, info: str) -> Any:
            return None

        @staticmethod
        async def _within(work: Any, timeout: float | None, late: Any) -> Any:
            try:
                return await asyncio.wait_for(work, timeout)
            except asyncio.TimeoutError as error:
                raise late() from error

    class Backend(httpcore.AsyncNetworkBackend):
        async def connect_tcp(
            self,
            host: str,
            port: int,
            timeout: float | None = None,
            local_address: str | None = None,
            socket_options: Iterable | None = None,
        ) -> There:
            stream = await hands.stream(CONNECT, host=host, number=port)
            try:
                await asyncio.wait_for(stream.receive(), timeout)
            except asyncio.TimeoutError as error:
                await stream.close()
                raise httpcore.ConnectTimeout() from error
            except (OSError, RuntimeError, EOFError) as error:
                raise httpcore.ConnectError(
                    f"{hands.place.label} did not reach {host}:{port}: {error}"
                ) from error
            return There(_Bytes(stream))

    return Backend()


def transport_of(hands: Any) -> Any:
    """The transport of an ``httpx`` client whose requests go out over there."""
    context = trusted()
    transport = httpx.AsyncHTTPTransport(verify=context)
    transport._pool = httpcore.AsyncConnectionPool(
        ssl_context=context, network_backend=_backend(hands)
    )
    return transport


__all__ = ["transport_of"]
