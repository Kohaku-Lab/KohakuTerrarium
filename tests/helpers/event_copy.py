"""Copy only the events of one session store into another."""

from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.terrarium.session.event_copy import EventCopy
from kohakuterrarium.terrarium.session.event_ids import EventIdMap


def copy_events_into(
    src: SessionStore,
    dst: SessionStore,
    event_ids: dict[str, EventIdMap] | None = None,
    renames: dict[str, str] | None = None,
) -> int:
    """Copy until caught up; return the number of events appended to ``dst``.

    ``event_ids`` receives one source to destination map per event namespace.
    """
    copy = EventCopy(src, dst, renames)
    copy.run()
    if event_ids is not None:
        event_ids.update(copy.event_ids)
    return copy.appended
