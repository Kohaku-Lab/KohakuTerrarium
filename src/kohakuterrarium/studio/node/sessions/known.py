"""What a node process tells its host of its sessions, and where the host keeps it."""

from typing import Any

from kohakuterrarium.studio.node.sessions.handles import (
    is_coming,
    order_kept,
    session_handle,
)
from kohakuterrarium.studio.sessions.handles import SessionListing
from kohakuterrarium.studio.sessions.live.tracking import keep, kept_files, release
from kohakuterrarium.studio.sessions.registry import meta_for
from kohakuterrarium.terrarium.creature.ops import (
    attach_policies_for,
    session_attach_policies_for,
)
from kohakuterrarium.terrarium.engine.engine import Terrarium

HOST_NODE = "_host"


def describe(engine: Terrarium, session_id: str) -> dict[str, Any]:
    """The facts of one session as plain data.

    ``session`` and ``listing`` are its handle and listing, ``coming`` whether it is
    still being resumed, ``order`` how the user arranged its lists, ``meta`` Studio's
    entry for it, ``path`` its file, ``kept_path`` the one name of that and
    ``policies`` what a client may attach to, for the session (under ``""``) and for
    each creature.
    """
    store = engine._session_stores.get(session_id)
    session = session_handle(engine, session_id)
    policies = {
        status["creature_id"]: attach_policies_for(engine, status["creature_id"])
        for status in session.creatures
    }
    listing = SessionListing(session_id, session.name, creatures=len(session.creatures))
    return {
        "session": session.to_dict(),
        "listing": listing.to_dict(),
        "coming": is_coming(engine, session_id),
        "order": order_kept(engine, session_id),
        "meta": dict(meta_for(engine).get(session_id) or {}),
        "path": None if store is None else str(store.path),
        "kept_path": None if store is None else store.kept_path,
        "policies": {"": session_attach_policies_for(engine, session_id), **policies},
    }


def about() -> dict[str, Any]:
    """The facts of the node itself: ``kept`` are the files somebody there keeps."""
    return {"kept": {str(path): by for path, by in kept_files()}}


def keep_facts(service: Any) -> None:
    """Have the host find what its node process told where that of others is."""
    directory = service.directory
    kept: dict[str, dict[str, str]] = {}

    def take(session_ids: set[str]) -> None:
        metas = meta_for(service)
        for session_id in session_ids:
            facts = directory.facts(session_id)
            if facts is not None and facts["meta"]:
                metas[session_id] = dict(facts["meta"])
            elif (metas.get(session_id) or {}).get("on_node", HOST_NODE) == HOST_NODE:
                metas.pop(session_id, None)
        now = directory.about.get("kept") or {}
        for path in kept.keys() - now.keys():
            release(path)
        for path in now.keys() - kept.keys():
            keep(path, now[path])
        kept.clear()
        kept.update(now)

    directory.on_change.insert(0, take)


__all__ = ["about", "describe", "keep_facts"]
