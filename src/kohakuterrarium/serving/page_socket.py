"""The WebSocket connections of the servers KT starts (``ws=`` of ``uvicorn.Config``)."""

from uvicorn.protocols.websockets.auto import AutoWebSocketsProtocol


class PageSocket(AutoWebSocketsProtocol):
    """Ends the connection of a page that stands still, such as one its phone froze.

    A page that answers no ping reads nothing either. Closing would wait until it
    has taken what is already written, and meanwhile keep all that creatures say.
    """

    def keepalive_timeout(self) -> None:
        super().keepalive_timeout()
        if self.transport.get_write_buffer_size():
            self.transport.abort()


__all__ = ["PageSocket"]
