"""Work a client goes on with after it answered the host."""

import asyncio

from kohakuterrarium.laboratory._internal.app.rights import OpenRequest


class Expected:
    """One request that counts as open until ``close()``; listed in ``open_ones``."""

    def __init__(
        self, node_id: str, request: OpenRequest, open_ones: "dict[str, Expected]"
    ) -> None:
        self.node_id = node_id
        self.request = request
        self._open = open_ones
        self._timer: asyncio.TimerHandle | None = None
        open_ones[request.request_id] = self

    def end_after(self, seconds: float) -> None:
        """Close it when nobody has after ``seconds``."""
        self._timer = asyncio.get_running_loop().call_later(seconds, self.close)

    def close(self) -> None:
        """Count the request as answered; closing again does nothing."""
        self._open.pop(self.request.request_id, None)
        if self._timer is not None:
            self._timer.cancel()


__all__ = ["Expected"]
