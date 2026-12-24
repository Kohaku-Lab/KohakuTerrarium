"""The sessions an engine is resuming, and the wait until one of them is back."""

import asyncio
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from kohakuterrarium.session.store import SessionStore


class RestoringStores(dict[str, "SessionStore"]):
    """Graph id to the saved session it is being restored from.

    A creature of such a graph has no session file yet: what it would do or be told
    now is recorded nowhere.
    """

    def __init__(self) -> None:
        super().__init__()
        self._over: dict[str, asyncio.Event] = {}

    def end(self, graph_id: str) -> None:
        """The graph runs with its session, or was taken away again."""
        self.pop(graph_id, None)
        if (over := self._over.pop(graph_id, None)) is not None:
            over.set()

    async def until_over(self, graph_id: str) -> None:
        """Return once the graph is not being restored."""
        while graph_id in self:
            await self._over.setdefault(graph_id, asyncio.Event()).wait()


__all__ = ["RestoringStores"]
