"""What a running command writes, sent on while it runs."""

import asyncio
from collections.abc import Callable
from pathlib import Path
from typing import Any

from kohakuterrarium.hypha.there.state import CreatureState

LOOK_S = 0.2
# Of what came since the last look, no more than this is sent: people read the end.
MOST = 128 * 1024


class Followed:
    """Sends the growing file of a command while the block runs."""

    def __init__(self, state: CreatureState, tell: Callable[..., None]) -> None:
        self._state, self._tell = state, tell
        self._task: asyncio.Task | None = None
        self._path: Path | None = None
        self._at = 0

    def follow(self, path: Path) -> None:
        """The command writes to ``path`` from now on."""
        self._state.allow(str(path))
        self._path = path
        self._tell({"writes_to": str(path)})
        self._task = asyncio.create_task(self._look())

    async def _look(self) -> None:
        while True:
            await asyncio.sleep(LOOK_S)
            self._send()

    def _send(self) -> None:
        try:
            size = self._path.stat().st_size
            if size <= self._at:
                return
            left_out = max(0, size - self._at - MOST)
            with self._path.open("rb") as file:
                file.seek(self._at + left_out)
                data = file.read(size - self._at - left_out)
        except OSError:
            return
        self._at = size
        self._tell({"out": left_out}, data)

    async def __aenter__(self) -> "Followed":
        return self

    async def __aexit__(self, *_: Any) -> None:
        if self._task is not None:
            self._task.cancel()


__all__ = ["Followed"]
