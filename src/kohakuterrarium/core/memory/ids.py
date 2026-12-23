"""Ids of notes that several creatures or sessions share: place, mark and name."""

import uuid

from kohakuterrarium.core.memory.model import KEPT, TEAM

GONE = "gone-"


def new_id(place: str, name: str) -> str:
    """The id of a change of the note ``name`` made now in ``place``."""
    return f"{place}:{uuid.uuid4().hex[:12]}:{name}"


def split_id(change_id: str) -> tuple[str, str, str]:
    """The place, mark and name in the id of a shared note, all empty for another id."""
    place, _, rest = change_id.partition(":")
    mark, _, name = rest.partition(":")
    return (place, mark, name) if place in (KEPT, TEAM) else ("", "", "")


def gone_id(change_id: str) -> str:
    """The id of the deletion of the note that ``change_id`` left."""
    place, mark, name = split_id(change_id)
    return f"{place}:{GONE}{mark}:{name}"
