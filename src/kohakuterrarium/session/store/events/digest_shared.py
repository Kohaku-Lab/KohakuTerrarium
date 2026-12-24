"""The event digests of files that are only read, shared by all readers of the process."""

import threading
from collections import OrderedDict, defaultdict
from collections.abc import Callable
from pathlib import Path

from kohakuterrarium.session.store.events.digest import EventDigest

_MOST_KEPT = 4
_Stamp = tuple[tuple[int, int], ...]


def _stamp(path: str) -> _Stamp:
    """Size and time of the file and of its write-ahead log."""
    found = []
    for name in (path, f"{path}-wal"):
        try:
            stat = Path(name).stat()
        except OSError:
            continue
        found.append((stat.st_size, stat.st_mtime_ns))
    return tuple(found)


class SharedDigests:
    """Finished digests by file and agent, each good while its file stays as it was.

    Readers of the same file wait for the one that builds. A reader never changes a
    digest, so all of them hold the same one.
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._building: defaultdict[str, threading.Lock] = defaultdict(threading.Lock)
        self._kept: OrderedDict[tuple[str, str], tuple[_Stamp, EventDigest]] = (
            OrderedDict()
        )

    def get(
        self,
        path: str,
        agent: str,
        build: Callable[[], EventDigest | None],
        least_events: int,
    ) -> EventDigest | None:
        """The digest of ``agent``, from ``build`` when none is kept for the file.

        One of fewer than ``least_events`` events is not kept.
        """
        with self._lock:
            building = self._building[path]
        with building:
            stamp = _stamp(path)
            with self._lock:
                kept = self._kept.get((path, agent))
                if kept is not None and kept[0] == stamp:
                    self._kept.move_to_end((path, agent))
                    return kept[1]
            digest = build()
            if digest is None or digest.count < least_events or _stamp(path) != stamp:
                return digest
            with self._lock:
                self._kept[path, agent] = (stamp, digest)
                self._kept.move_to_end((path, agent))
                while len(self._kept) > _MOST_KEPT:
                    self._kept.popitem(last=False)
            return digest


__all__ = ["SharedDigests"]
