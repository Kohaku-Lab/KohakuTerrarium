"""What the creatures of a session file are called, also those that left it."""

import re
from typing import Any

from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.terrarium.graph.manifest import LEFT_KEY, MANIFEST_KEY

# A record key made from a creature's id; how many events have its name at the latest.
_MINTED = re.compile(r".+_[0-9a-f]{8}(?:_\d+)?")
_FIRST_EVENTS = 8


def member_names(store: SessionStore, meta: dict[str, Any]) -> dict[str, str]:
    """The name behind every creature id that ``store`` knows.

    A creature whose name was taken keeps its records under a key made from its id;
    those keys are in it too.
    """
    graph = meta.get(MANIFEST_KEY) or {}
    names = dict(meta.get(LEFT_KEY) or {})
    for channel in graph.get("channels") or ():
        names |= {line[0]: line[1] for line in channel.get("attendance") or ()}
    for one in graph.get("creatures") or ():
        shown = one.get("display_name") or one.get("name")
        ids = (one.get("creature_id"), *(one.get("former_ids") or ()))
        names |= {own: shown for own in ids if own and shown}
        if shown and _MINTED.fullmatch(str(one.get("name"))):
            names[one["name"]] = shown
    for key in meta.get("agents") or ():
        if key not in names and _MINTED.fullmatch(key):
            if name := _own_name(store, key):
                names[key] = name
    return {own: name for own, name in names.items() if own != name}


def _own_name(store: SessionStore, key: str) -> str:
    """What the creature recorded under ``key`` said that it is called."""
    for event in store.get_events_in_seq_range(key, 0, _FIRST_EVENTS):
        if event.get("type") == "activity:session_info":
            return str(event.get("agent_name") or "")
    return ""
