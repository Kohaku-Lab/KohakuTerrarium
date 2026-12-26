"""Who listens to a channel on other machines, as those tell it.

Whoever speaks in a channel marks who reads the message at once, so it has to know who
hears it elsewhere and who of them is active there.
"""

import asyncio
from collections.abc import Callable, Iterable
from typing import Any

from kohakuterrarium.laboratory._internal.client import (
    OperationUnknownError,
    RequestRefusedError,
)
from kohakuterrarium.terrarium.attention.hearers import Listener, listeners_here
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

LISTENERS = "listeners"
# Changes that come together are told once; what did not arrive is told again.
TOGETHER_SECONDS = 0.2
RETRY_SECONDS = 10.0
# So long who changes the listeners waits for the peers to know it.
KNOWN_SECONDS = 1.0

# (peer, graph of the one that speaks, channel)
Key = tuple[str, str, str]


class PeerListeners:
    """Tells peers who listens to their channels here, and keeps what they tell."""

    def __init__(
        self,
        engine: Any,
        heard: Callable[[], Iterable[tuple[Key, set[str]]]],
        ask: Callable[[str, str, Any], Any],
    ) -> None:
        self._engine = engine
        # Each channel of a peer that is heard here, and the graphs that hear it.
        self._heard = heard
        self._ask = ask
        self.known: dict[Key, list[Listener]] = {}
        # What each peer was told last; None for one that does not take it.
        self._told: dict[Key, list[dict[str, Any]] | None] = {}
        self._changed = False
        self._task: asyncio.Task | None = None
        self._telling: set[asyncio.Task] = set()
        # What is told later is newer.
        self._in_order = asyncio.Lock()

    # -- telling ------------------------------------------------------------

    def tell_anew(self, key: Key) -> None:
        """A peer that is subscribed to again may know nothing any more."""
        self._told.pop(key, None)
        self.look()

    def look(self) -> None:
        """Tell the peers soon what changed, if anything did."""
        if not any(True for _ in self._heard()):
            return
        self._changed = True
        if self._task is None or self._task.done():
            try:
                loop = asyncio.get_running_loop()
            except RuntimeError:
                return
            self._task = loop.create_task(self._run())

    async def tell_now(self) -> None:
        """Return once the peers know who listens; one that is late hears it by itself."""
        if not any(True for _ in self._heard()):
            return
        self.look()
        telling = asyncio.create_task(self._tell_all())
        self._telling.add(telling)
        telling.add_done_callback(self._telling.discard)
        await asyncio.wait({telling}, timeout=KNOWN_SECONDS)

    def close(self) -> None:
        for task in (*self._telling, *([self._task] if self._task else [])):
            task.cancel()

    async def _run(self) -> None:
        wait = TOGETHER_SECONDS
        while self._changed:
            await asyncio.sleep(wait)
            self._changed = False
            wait = TOGETHER_SECONDS
            if not await self._tell_all():
                self._changed, wait = True, RETRY_SECONDS

    async def _tell_all(self) -> bool:
        """Tell every peer what it does not know yet; whether all of it arrived."""
        async with self._in_order:
            return await self._tell_new()

    async def _tell_new(self) -> bool:
        now = {}
        for key, graphs in self._heard():
            now[key] = [
                one.to_dict() for one in listeners_here(self._engine, graphs, key[2])
            ]
        self._told = {key: said for key, said in self._told.items() if key in now}
        new = [
            key
            for key, said in now.items()
            if self._told.get(key, ()) is not None and self._told.get(key) != said
        ]
        arrived = await asyncio.gather(*(self._tell(key, now[key]) for key in new))
        return all(arrived)

    async def _tell(self, key: Key, listeners: list[dict[str, Any]]) -> bool:
        peer, graph_id, channel = key
        body = {"graph_id": graph_id, "channel": channel, "listeners": listeners}
        try:
            answer = await self._ask(peer, LISTENERS, body)
        except (OperationUnknownError, RequestRefusedError):
            self._told[key] = None
        except Exception as exc:  # noqa: BLE001 - it is told again
            logger.debug("a peer was not told who listens", peer=peer, error=str(exc))
            return False
        else:
            # An older peer answers that it does not know the question.
            self._told[key] = None if "error" in answer else listeners
        return True

    # -- being told -----------------------------------------------------------

    def heed(self, key: Key, listeners: list[dict[str, Any]]) -> None:
        self.known[key] = [Listener.from_dict(one) for one in listeners]

    def forget(self, key: Key) -> None:
        self.known.pop(key, None)

    def at(self, key: Key) -> list[Listener]:
        """The listeners of a peer; one without a name while it did not say."""
        return self.known.get(key, [Listener(f"?{key[0]}", "")])


__all__ = ["LISTENERS", "PeerListeners"]
