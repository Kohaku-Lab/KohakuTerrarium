"""The WebSocket connections of the servers KT starts (``ws=`` of ``uvicorn.Config``)."""

import weakref
from typing import Any

from uvicorn.protocols.websockets.auto import AutoWebSocketsProtocol

from kohakuterrarium.utils.timing.clock import awake

# In the extensions of a socket's scope: a weak reference to its :class:`PageSocket`.
SOCKET = "kohakuterrarium.socket"
# So much is unpacked at a time while ``most`` holds; it can grow a thousandfold.
PIECE = 1024


class PageSocket(AutoWebSocketsProtocol):
    """Ends the connection of a page that stands still, such as one its phone froze.

    A page that answers no ping reads nothing either. Closing would wait until it
    has taken what is already written, and meanwhile keep all that creatures say.
    ``is_line`` marks the line of a machine, which judges by itself whether it is lost.
    One that sends more than ``most`` bytes, as they come and unpacked, is cut off.
    """

    heard_at = 0.0
    is_line = False
    most: int | None = None
    _came = 0

    def data_received(self, data: bytes) -> None:
        self.heard_at = awake()
        start = 0
        while self.most is not None and start < len(data):
            piece = data[start : start + PIECE]
            start += len(piece)
            self._came += len(piece)
            super().data_received(piece)
            if self.most is not None and self._came > self.most:
                self.transport.abort()
                return
        if start < len(data):
            super().data_received(data[start:])

    def send_receive_event_to_app(self) -> None:
        if self.most is not None:
            self._came += sum(len(frame) for frame in self.frames)
        super().send_receive_event_to_app()

    def handle_connect(self, event: Any) -> None:
        super().handle_connect(event)
        if (scope := getattr(self, "scope", None)) is not None:
            scope["extensions"][SOCKET] = weakref.ref(self)

    def keepalive_timeout(self) -> None:
        if self.is_line:
            # The answer to a ping waits behind a long message.
            self.pong_timer = None
            self.schedule_ping()
            return
        super().keepalive_timeout()
        if self.transport.get_write_buffer_size():
            self.transport.abort()


__all__ = ["SOCKET", "PageSocket"]
