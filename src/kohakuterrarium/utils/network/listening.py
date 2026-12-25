"""A server on Windows goes on listening when somebody breaks off while connecting.

Python up to 3.13 closes the listening socket there, and the server answers nobody
until it is started again.
"""

import asyncio
import socket
import struct
import sys
from typing import Any

_WINDOWS = sys.platform == "win32"
if _WINDOWS:
    import _overlapped

# What Windows says of a connection that is gone: the name was deleted, the
# connection was aborted, the socket is not connected.
_GONE = frozenset({64, 1236, 10057})


def keep_listening() -> None:
    """Have every listener of this process outlive such a connection; again does nothing."""
    if _WINDOWS:
        asyncio.IocpProactor.accept = _accept


def _accept(proactor: Any, listener: socket.socket) -> asyncio.Future:
    return _NextConnection(proactor, listener)


def _broke_off(error: BaseException) -> bool:
    return isinstance(error, (ConnectionResetError, ConnectionAbortedError)) or (
        getattr(error, "winerror", None) in _GONE
    )


class _NextConnection(asyncio.Future):
    """The next connection of ``listener`` that comes whole, with its address."""

    def __init__(self, proactor: Any, listener: socket.socket) -> None:
        super().__init__(loop=proactor._loop)
        self._proactor, self._listener = proactor, listener
        self._under_way: asyncio.Future | None = None
        self._ask_again()

    def _ask(self) -> None:
        proactor, listener = self._proactor, self._listener
        proactor._register_with_iocp(listener)
        conn = proactor._get_accept_socket(listener.family)
        overlapped = _overlapped.Overlapped(0)
        try:
            overlapped.AcceptEx(listener.fileno(), conn.fileno())
        except OSError:
            conn.close()
            raise

        def connected(_transferred: int, _key: int, done: Any) -> tuple:
            done.getresult()
            conn.setsockopt(
                socket.SOL_SOCKET,
                _overlapped.SO_UPDATE_ACCEPT_CONTEXT,
                struct.pack("@P", listener.fileno()),
            )
            conn.settimeout(listener.gettimeout())
            return conn, conn.getpeername()

        def came(tried: asyncio.Future) -> None:
            error = None if tried.cancelled() else tried.exception()
            if self.done() or tried.cancelled() or error is not None:
                conn.close()
            if self.done():
                return
            if tried.cancelled():
                super(_NextConnection, self).cancel()
            elif error is None:
                self.set_result(tried.result())
            elif _broke_off(error):
                self._ask_again()
            else:
                self.set_exception(error)

        self._under_way = proactor._register(overlapped, listener, connected)
        self._under_way.add_done_callback(came)

    def _ask_again(self) -> None:
        if self.done():
            return
        try:
            self._ask()
        except OSError as error:
            if _broke_off(error):
                self._loop.call_soon(self._ask_again)
            else:
                self.set_exception(error)

    def cancel(self, msg: Any = None) -> bool:
        if self._under_way is not None:
            self._under_way.cancel()
        return super().cancel(msg)


__all__ = ["keep_listening"]
