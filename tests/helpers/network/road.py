"""The line between a terminal and a server far away: it can go, and come back."""

import socket
import threading
from collections.abc import Iterator
from contextlib import contextmanager, suppress


class Road:
    """A port on this computer that leads to the one of a server.

    What is sent while it is cut is lost and nobody is told, as on a line that is gone;
    a connection of before stays lost once the road is open again.
    """

    def __init__(self, port: int) -> None:
        self._port = port
        self._door = socket.create_server(("127.0.0.1", 0))
        self.url = f"http://127.0.0.1:{self._door.getsockname()[1]}"
        # bytes that came from the server
        self.brought = 0
        self._there = self._back = True
        # the sockets whose bytes are lost, and all there are
        self._lost: set[socket.socket] = set()
        self._open: set[socket.socket] = set()
        threading.Thread(target=self._accept, daemon=True).start()

    def cut(self, answers_only: bool = False, words_only: bool = False) -> None:
        """Nothing gets through; with ``answers_only`` the server still hears everything,
        with ``words_only`` the terminal does."""
        self._there, self._back = answers_only, words_only
        if not answers_only and not words_only:
            self._lost |= self._open

    def mend(self) -> None:
        self._there = self._back = True

    def close(self) -> None:
        self._door.close()
        for one in list(self._open):
            with suppress(OSError):
                one.shutdown(socket.SHUT_RDWR)
            one.close()

    def _accept(self) -> None:
        while True:
            try:
                near, _ = self._door.accept()
            except OSError:
                return
            far = socket.create_connection(("127.0.0.1", self._port))
            self._open |= {near, far}
            for source, target in ((near, far), (far, near)):
                carry = (source, target, source is far)
                threading.Thread(target=self._carry, args=carry, daemon=True).start()

    def _carry(self, source: socket.socket, target: socket.socket, back: bool) -> None:
        try:
            while data := source.recv(65536):
                if not (self._back if back else self._there):
                    self._lost.add(source)
                if source in self._lost:
                    continue
                self.brought += len(data) if back else 0
                target.sendall(data)
        except OSError:
            pass
        if source not in self._lost:
            target.close()


@contextmanager
def road_to(port: int) -> Iterator[Road]:
    road = Road(port)
    try:
        yield road
    finally:
        road.close()
