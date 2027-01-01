"""The agents outside KT that were in deleted conversations: their visits end (blocking)."""

from collections.abc import Iterable
from pathlib import Path

from kohakuterrarium.session.machines.holder import MIRROR_FOLDER
from kohakuterrarium.session.readonly.metadata import read_session_meta
from kohakuterrarium.session.readonly.target import SUCCESSOR_KEY
from kohakuterrarium.session.store.lifecycle.brief import opened_briefly
from kohakuterrarium.session.store.records.guests import GUESTS, guests_in
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


def guests_of(files: Iterable[Path]) -> set[str]:
    """The agents whose place goes with these files."""
    guests: set[str] = set()
    for path in filter(Path.exists, files):
        try:
            meta = read_session_meta(path, keys=(GUESTS, SUCCESSOR_KEY))
        except Exception as error:  # noqa: BLE001 - a damaged file is deleted too
            logger.warning("Its guests are not known", path=str(path), error=str(error))
            continue
        # Those of a file that a merge replaced sit in the merged session.
        if not meta.get(SUCCESSOR_KEY):
            guests |= {*guests_in(meta)}
    return guests


def end_visits(path: Path) -> None:
    """Have the session at ``path`` know no guest, and close what they asked the user."""
    if not guests_of([path]):
        return
    # A machine may still send its last events, which are counted: none is added to them.
    is_copy = path.parent.name == MIRROR_FOLDER
    try:
        with opened_briefly(path) as store:
            for guest_id, place in store.guests_noted().items():
                name = place["name"]
                for question in () if is_copy else store.open_questions(name):
                    ended = {"widget_id": question, "reason": "cancelled"}
                    store.append_event(name, "widget_close", ended)
                store.note_open_questions(name, [])
                store.forget_guest(guest_id)
    except Exception as error:  # noqa: BLE001 - the session is back all the same
        logger.warning("Its guests stay listed", path=str(path), error=str(error))


__all__ = ["end_visits", "guests_of"]
