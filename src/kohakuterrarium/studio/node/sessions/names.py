"""The name of a session on its machine while it is part of a team on several."""

from typing import Any

from kohakuterrarium.studio.node.sessions.listed import show_in_lists
from kohakuterrarium.studio.sessions.registry import meta_for
from kohakuterrarium.terrarium.service.node.registry import node_op
from kohakuterrarium.terrarium.session.joined_name import (
    LENT_NAME_KEY,
    NAME_KEYS,
    is_chosen,
    write_name,
)
from kohakuterrarium.terrarium.session.observers import announce_change
from kohakuterrarium.terrarium.session.shown_name import shown_name


@node_op("sessions.name_chosen")
async def name_chosen_op(service: Any, *, session_id: str, chosen: bool = True) -> None:
    """Note in its file the name the session has, and whether a person gave it."""
    meta = file_meta(service, session_id)
    if meta is not None:
        write_name(meta, shown_name(service.engine, session_id), chosen=chosen)
        announce_change(service.engine, session_id)


@node_op("sessions.name_fact")
async def name_fact_op(service: Any, *, session_id: str) -> dict[str, Any]:
    """What the session is called, whether a person said so, and since when it is."""
    engine, meta = service.engine, file_meta(service, session_id) or {}
    known = meta_for(engine).get(session_id) or {}
    keys = (*NAME_KEYS, "agents", "terrarium_name")
    return {
        "name": shown_name(engine, session_id, known.get("name") or ""),
        "chosen": is_chosen({key: meta.get(key) for key in keys}),
        "created": meta.get("created_at") or known.get("created_at") or "",
    }


@node_op("sessions.lend_name")
async def lend_name_op(
    service: Any, *, session_id: str, name: str, chosen: bool, source: str
) -> str:
    """Call the session like ``source``, another part of its team; its name now.

    It remembers its own name, unless ``source`` is empty.
    """
    meta = file_meta(service, session_id)
    if meta is not None:
        lent = meta.get(LENT_NAME_KEY) or {}
        own = {key: meta.get(key) for key in NAME_KEYS}
        if lent and lent["name"] == own["name"]:
            own = lent["own"]
        meta[LENT_NAME_KEY] = source and {"own": own, "name": name, "source": source}
        write_name(meta, name, chosen=chosen)
        announce_change(service.engine, session_id)
    _show(service, session_id, name)
    await show_in_lists(service.engine, session_id)
    return name


@node_op("sessions.own_name")
async def own_name_op(service: Any, *, session_id: str, apart_from: list[str]) -> str:
    """Give the session its own name back if it is called like one of ``apart_from``.

    Returns the name it has now, empty when nothing changed.
    """
    meta = file_meta(service, session_id)
    lent = (meta.get(LENT_NAME_KEY) if meta is not None else None) or {}
    if lent.get("source") not in apart_from:
        return ""
    meta[LENT_NAME_KEY] = None
    if lent["name"] != meta.get("name"):
        return ""
    for key, value in lent["own"].items():
        meta[key] = value
    announce_change(service.engine, session_id)
    name = shown_name(service.engine, session_id)
    _show(service, session_id, name)
    await show_in_lists(service.engine, session_id)
    return name


def file_meta(service: Any, session_id: str) -> Any:
    """What the file of a running session says about it; None without one to write."""
    store = service.engine._session_stores.get(session_id)
    return None if store is None or getattr(store, "_readonly", False) else store.meta


def _show(service: Any, session_id: str, name: str) -> None:
    if (known := meta_for(service.engine).get(session_id)) is not None:
        known["name"] = name
