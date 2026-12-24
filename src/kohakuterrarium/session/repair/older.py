"""Keep what an older version of KT wrote into the old file of a converted session.

A session converted to a newer format goes on in a new file. A version of KT that
does not know the format still opens the old file and goes on there. That becomes a
session of its own, a copy of the old file, and a line in the chat of the converted
one tells of it. Both files stay as they are (blocking).
"""

from collections.abc import Mapping
from contextlib import ExitStack
from datetime import datetime, timezone
from glob import escape
from pathlib import Path
from uuid import uuid4

from kohakuterrarium.errors import SessionLockedError
from kohakuterrarium.session.file_note import WENT_ON
from kohakuterrarium.session.repair.note import add_file_note
from kohakuterrarium.session.files import normalize_session_stem
from kohakuterrarium.session.migrations.artifacts import copy_artifacts
from kohakuterrarium.session.migrations.v4.copying import (
    BUILDING_SUFFIX,
    copy_database,
    discard,
    place,
)
from kohakuterrarium.session.readonly.metadata import read_session_meta
from kohakuterrarium.session.repair.mark import (
    SOURCE_KEY,
    FileMark,
    file_mark,
    taken_events,
)
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.fork import meta_of_its_own
from kohakuterrarium.session.store.identity import new_conversation_id
from kohakuterrarium.session.unused import START_EVENTS
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

_SUFFIX = "-older"
# Old files read since they changed that held nothing new, with their marks.
_nothing_new: dict[str, FileMark | None] = {}


def keep_older_writes(session: Path) -> Path | None:
    """Make a session of what was added to the old file of ``session``; None if nothing.

    A session somebody is writing to is left for another time.
    """
    records = read_session_meta(session, keys=(SOURCE_KEY,)).get(SOURCE_KEY)
    if not isinstance(records, dict):
        return None
    made = [_look_at(session, session.with_name(name)) for name in records]
    return next(filter(None, made), None)


def _look_at(session: Path, old: Path) -> Path | None:
    if old == session or normalize_session_stem(old) != normalize_session_stem(session):
        # A copy under another name has no old file beside it.
        return None
    mark = file_mark(old)
    record = read_session_meta(session, keys=(SOURCE_KEY,))[SOURCE_KEY][old.name]
    if mark is None or mark == record.get("mark") or _nothing_new.get(str(old)) == mark:
        return None
    try:
        store = SessionStore(session, writer_lock=True)
    except SessionLockedError:
        return None
    try:
        ends = _said_more(old, record.get("events") or {})
        if ends is None:
            _nothing_new[str(old)] = mark
            return None
        now = {"mark": mark, "events": ends, "taken": taken_events(record)}
        return _keep(store, session, old, {**record, **now})
    finally:
        store.close(update_status=False)


def _said_more(old: Path, known: Mapping[str, int]) -> dict[str, int] | None:
    """How many events ``old`` has now, if some are more than a start records."""
    with_old = SessionStore.open_readonly(old)
    try:
        ends = with_old.event_ends()
        more = any(
            event.get("type") not in START_EVENTS
            for name in ends
            for event in with_old.get_events_from_seq(name, known.get(name, 0))
        )
        return ends if more else None
    finally:
        with_old.close(update_status=False)


def _keep(store: SessionStore, session: Path, old: Path, record: dict) -> Path:
    earlier = record.get("kept")
    target = session.with_name(earlier) if earlier else None
    if target is None or _was_opened(target, record.get("kept_mark")):
        target = _free_name(old)
        earlier = None
    title = _copy_as_own(store, old, target)
    record |= {"kept": target.name, "kept_mark": file_mark(target)}
    store.meta[SOURCE_KEY] = {**store.meta[SOURCE_KEY], old.name: record}
    if earlier is None:
        add_file_note(store, WENT_ON, file=str(old), session=title)
    logger.warning("An older KT went on", file=str(old), kept_as=str(target))
    return target


def _was_opened(copy: Path, mark: FileMark | None) -> bool:
    """Whether a copy is not as it was made, so that it cannot be made again."""
    return file_mark(copy) != mark or any(
        copy.parent.glob(f"{escape(copy.name)}[.-]v*")
    )


def _free_name(old: Path) -> Path:
    stem = old.name.partition(".kohakutr")[0]
    number = 1
    while True:
        name = f"{stem}{_SUFFIX}{number if number > 1 else ''}"
        if not any(old.parent.glob(f"{escape(name)}.kohakutr*")):
            return old.with_name(f"{name}.kohakutr")
        number += 1


def _copy_as_own(store: SessionStore, old: Path, target: Path) -> str:
    """Copy ``old`` to ``target`` as a session of its own; return its title.

    Like a fork it gets no Drives: two sessions must not work on the same ones.
    """
    building = target.with_name(f".{uuid4().hex}{BUILDING_SUFFIX}")
    with ExitStack() as cleanup:
        cleanup.callback(discard, building)
        copy_database(old, building)
        copy = SessionStore(building)
        try:
            meta = copy.load_meta()
            named = store.meta.get("name") or meta.get("name")
            agents = meta.get("agents") or [""]
            title = f"{named or meta.get('terrarium_name') or agents[0]} (older KT)"
            lineage = meta.get("lineage")
            parent = store.meta.get("session_id")
            own = meta_of_its_own(meta)
            for key in meta.keys() - own.keys() - {"format_version"}:
                copy.meta.pop(key, None)
            copy.meta.update(
                own
                | {
                    "session_id": target.name.removesuffix(".kohakutr"),
                    "conversation_id": new_conversation_id(),
                    "name": title,
                    "status": "paused",
                    "conversation_open": False,
                    "lineage": {
                        **(lineage if isinstance(lineage, dict) else {}),
                        "fork": {
                            "parent_session_id": parent,
                            "fork_point": None,
                            "fork_created_at": datetime.now(timezone.utc).isoformat(),
                        },
                    },
                }
            )
            copy.flush()
        finally:
            copy.close(update_status=False)
        copy_artifacts(old, target, Path(f"{building}.artifacts"))
        place(building, target)
    return title
