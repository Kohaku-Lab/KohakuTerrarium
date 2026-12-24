"""How far the restoring of a session's conversations is."""

from collections.abc import Iterator, Mapping
from contextlib import contextmanager

from kohakuterrarium.utils.progress import ProgressSink, counted_work

# How much of a conversation is restored once each step is over. The last step
# waits for its creature, which is built after all conversations are read.
READ, PREPARED, REBUILT = 0.3, 0.45, 0.85


class RestoreCount:
    """Reports the share of all creatures' events that is restored, as "loading"."""

    def __init__(self, progress: ProgressSink, events: Mapping[str, int]) -> None:
        self._progress = progress
        self._events = events
        self._total = sum(events.values())
        self._done: dict[str, float] = {}
        self._told = 0

    def reach(self, namespace: str, share: float) -> None:
        """``share`` of the conversation of ``namespace`` is restored."""
        self._done[namespace] = share * self._events.get(namespace, 0)
        done = int(sum(self._done.values()))
        if done > self._told:
            self._told = done
            self._progress("loading", done, self._total)

    @contextmanager
    def step(self, namespace: str, start: float, end: float) -> Iterator[None]:
        """Count the work of the block as the way from ``start`` to ``end``."""

        def tell(share: float) -> None:
            self.reach(namespace, start + (end - start) * share)

        with counted_work(tell):
            yield
        tell(1)
