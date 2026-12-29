"""The proxy of a user in front of KT, as Tailscale Serve or Caddy is one."""

import socket
import threading
from contextlib import suppress

_HEAD_ENDS = b"\r\n\r\n"
_OWN = (b"host:", b"x-forwarded-", b"connection:")


class OwnAddress:
    """Leads to ``port`` of this computer under the name ``name``, which it passes on as the
    ``Host``, with the address of who asked. Its own address is :attr:`url`."""

    def __init__(self, port: int, name: str, asks: str = "100.101.102.103") -> None:
        self._port, self.name = port, name
        self._added = (
            f"Host: {name}\r\nX-Forwarded-For: {asks}\r\n"
            f"X-Forwarded-Host: {name}\r\nX-Forwarded-Proto: https\r\n"
        ).encode("ascii")
        self._socket = socket.create_server(("127.0.0.1", 0))
        self.url = f"http://127.0.0.1:{self._socket.getsockname()[1]}"

    def __enter__(self) -> "OwnAddress":
        threading.Thread(target=self._accept, daemon=True).start()
        return self

    def __exit__(self, *_exc) -> None:
        # A closed socket alone does not end an ``accept`` on every system.
        with suppress(OSError):
            self._socket.shutdown(socket.SHUT_RDWR)
        self._socket.close()

    def _accept(self) -> None:
        while True:
            try:
                client, _ = self._socket.accept()
            except OSError:
                return
            threading.Thread(target=self._lead, args=(client,), daemon=True).start()

    def _lead(self, client: socket.socket) -> None:
        with client, socket.create_connection(("127.0.0.1", self._port)) as kt:
            with suppress(OSError):
                data = b""
                while _HEAD_ENDS not in data:
                    if not (more := client.recv(65536)):
                        return
                    data += more
                kt.sendall(self._rewritten(data))
                threading.Thread(
                    target=_pass_on, args=(client, kt), daemon=True
                ).start()
                _pass_on(kt, client)

    def _rewritten(self, data: bytes) -> bytes:
        head, _, body = data.partition(_HEAD_ENDS)
        asked, *lines = head.split(b"\r\n")
        is_socket = any(line.lower().startswith(b"upgrade:") for line in lines)
        kept = [line for line in lines if not line.lower().startswith(_OWN)]
        # One request for each connection, so that every one gets its name.
        connection = b"Upgrade" if is_socket else b"close"
        added = self._added + b"Connection: " + connection
        return b"\r\n".join([asked, *kept, added]) + _HEAD_ENDS + body


def _pass_on(source: socket.socket, target: socket.socket) -> None:
    with suppress(OSError):
        while data := source.recv(65536):
            target.sendall(data)
        target.shutdown(socket.SHUT_WR)


__all__ = ["OwnAddress"]
