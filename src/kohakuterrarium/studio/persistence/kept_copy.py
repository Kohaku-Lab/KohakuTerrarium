"""Read the messages of a creature whose machine is away from this computer's copy."""

import asyncio
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from kohakuterrarium.core.conversation.continuation import (
    encode_branch_view,
    load_persisted_branch_view,
)
from kohakuterrarium.session.history.records import history_detail, history_page
from kohakuterrarium.session.readonly.metadata import read_session_meta
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.joined.names import MANIFEST_KEY
from kohakuterrarium.terrarium.multi_node.record import record_of
from kohakuterrarium.terrarium.multi_node.routing import unheard_creature


@dataclass(frozen=True)
class KeptCopy:
    """The records of one creature in the file its machine sent them to."""

    path: Path
    graph_id: str
    creature_id: str
    record_key: str

    async def page(self, **kwargs: Any) -> dict[str, Any]:
        """One page of its history, as the creature itself would answer."""

        def read(store: SessionStore) -> dict[str, Any]:
            view = load_persisted_branch_view(store, self.record_key)
            return history_page(
                store,
                self.record_key,
                session_id=self.graph_id,
                envelope={
                    "creature_id": self.creature_id,
                    "session_id": self.graph_id,
                    "branch_view": encode_branch_view(view),
                },
                **kwargs,
            )

        return await self._read(read)

    async def detail(self, **kwargs: Any) -> dict[str, Any]:
        """One record in full."""
        return await self._read(
            lambda store: history_detail(
                store, self.record_key, session_id=self.graph_id, **kwargs
            )
        )

    async def event(self, event_id: int) -> dict[str, Any]:
        """One event in full; ``KeyError`` when there is none."""
        event = await self._read(
            lambda store: store.get_event_by_id(self.record_key, event_id)
        )
        if event is None:
            raise KeyError(f"event {event_id} not found")
        return {"event": event, "creature_id": self.creature_id}

    async def _read(self, read: Callable[[SessionStore], Any]) -> Any:
        def run() -> Any:
            store = SessionStore.open_readonly(self.path)
            try:
                return read(store)
            finally:
                store.close()

        return await asyncio.to_thread(run)


async def kept_copy(service: Any, session_id: str, name: str) -> KeptCopy | None:
    """The copy for the creature called ``name``; None unless its machine is away."""
    mirror = getattr(service, "mirror", None)
    if mirror is None:
        return None
    absent = unheard_creature(service, name, session_id)
    if absent is None or absent.connected:
        return None
    mirror.checkpoint(absent.graph_id)
    path = mirror.path_of(absent.graph_id)
    meta = await asyncio.to_thread(_meta, path)
    if meta is None:
        return None
    key = _record_key(service, absent.node, absent.creature_id, meta)
    if key is None:
        return None
    return KeptCopy(path, absent.graph_id, absent.creature_id, key)


def _meta(path: Path) -> dict[str, Any] | None:
    keys = (MANIFEST_KEY, "agents")
    return dict(read_session_meta(path, keys=keys)) if path.exists() else None


def _record_key(
    service: Any, node: str, creature_id: str, meta: dict[str, Any]
) -> str | None:
    """The name its records have in the file, whatever it is called now."""
    for one in (meta.get(MANIFEST_KEY) or {}).get("creatures") or ():
        if creature_id in (one["creature_id"], *(one.get("former_ids") or ())):
            return one["name"]
    listed = record_of(service).creatures.get(node, ())
    known = next((one for one in listed if one.creature_id == creature_id), None)
    recorded = set(meta.get("agents") or ())
    names = (*known.former_names, known.name) if known else ()
    return next((name for name in names if name in recorded), None)


__all__ = ["KeptCopy", "kept_copy"]
