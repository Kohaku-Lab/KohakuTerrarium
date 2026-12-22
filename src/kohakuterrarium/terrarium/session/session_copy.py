"""One session store's whole content copied into another store."""

from collections.abc import Iterable, Iterator, Mapping

from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.terrarium.session.event_copy import EventCopy
from kohakuterrarium.terrarium.session.event_ids import EventIdMap
from kohakuterrarium.terrarium.session.record_copy import RecordCopy


class SessionCopy:
    """Copy ``src`` into ``dst`` while ``src`` keeps recording.

    :meth:`warm` copies ahead in small pieces from a worker thread.
    :meth:`finish` runs with no writer active and adds what is missing.
    Rows of a record key in ``renames`` are written under the new one.
    """

    def __init__(
        self,
        src: SessionStore,
        dst: SessionStore,
        renames: Mapping[str, str] | None = None,
    ) -> None:
        self.src = src
        self.dst = dst
        self.renames = dict(renames or {})
        self.events = EventCopy(src, dst, self.renames)
        self.records = RecordCopy(src, dst, self.renames)

    def warm(self) -> Iterator[None]:
        """Yield after each bounded piece until little is left to copy."""
        yield from self.records.warm()
        yield from self.events.warm()

    def reopened(self, dst: SessionStore) -> None:
        """Continue into ``dst``, the same file opened again."""
        self.dst = self.events.dst = dst
        self.records.reopened(dst)

    def finish(
        self, live: Iterable[str], *, duplicate: bool = False
    ) -> dict[str, EventIdMap]:
        """Complete the copy (blocking); return the new ids per ``src`` namespace."""
        for store in (self.src, self.dst):
            store.submit(lambda: None).result()
        self.events.run()
        ids = self.events.event_ids
        self.records.finish(live, ids, duplicate=duplicate)
        return ids
