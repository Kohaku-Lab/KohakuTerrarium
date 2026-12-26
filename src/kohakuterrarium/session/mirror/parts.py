"""Take the part of a session that a machine recorded after another one had it."""

import asyncio
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any

from kohakuterrarium.laboratory._internal.app.app import AppMessage
from kohakuterrarium.session.machines.holder import MACHINE_KEYS
from kohakuterrarium.session.machines.parts import (
    AHEAD_KEY,
    COMPLETE_KEY,
    PART_KEY,
    branch_of,
    is_part,
    part_from,
)
from kohakuterrarium.session.mirror.files import is_file_name
from kohakuterrarium.session.run_sync.marks import HELD, MISSING
from kohakuterrarium.session.run_sync.receive import RunReceiver, runs_missing
from kohakuterrarium.session.store import SessionStore


class MirrorPartsMixin:
    """Ask machines for such a part, keep it beside the mirrors and tell of it."""

    # Owned by the files part.
    path_of: Callable[[str], Path]
    release: Callable[[str], None]
    store_for: Callable[[str], SessionStore]
    # Owned by the metadata part.
    _clock_ahead: Callable[[str], float]
    # Owned by the owners part.
    _deleted: set[str]
    _handed_to: dict[str, tuple[str, object]]
    _had: Callable[[str, str], bool]
    _is_from: Callable[[Any, str], bool]
    _meta_of: Callable[[str, tuple[str, ...]], Mapping[str, Any]]
    # Owned by the writer.
    _runs: RunReceiver

    def _init_parts_state(self) -> None:
        # Told of each part that is complete.
        self.on_part: Callable[[str], None] = lambda _part_id: None

    def _parting(self, session_id: str, sender: str) -> dict[str, Any]:
        if session_id in self._deleted or not self.path_of(session_id).exists():
            return {}
        if session_id in self._handed_to:
            return {"unsettled": True}
        part = part_from(session_id, self._meta_of(session_id, MACHINE_KEYS), sender)
        return {} if part is None else {"part": part}

    def _admits(self, part_id: str, body: Mapping[str, Any], sender: str) -> bool:
        """Whether there is a part, or ``body`` begins one that ``sender`` was asked for.

        Which session it belongs to is written down here and not taken from a worker.
        """
        if self.path_of(part_id).exists():
            return True
        said = body.get("meta") if isinstance(body.get("meta"), dict) else {}
        said = said.get(PART_KEY)
        session_id = said.get("session_id") if isinstance(said, dict) else None
        if not is_file_name(session_id) or is_part(session_id):
            return False
        part = self._parting(session_id, sender).get("part")
        if part is None or part["id"] != part_id:
            return False
        part[AHEAD_KEY] = self._clock_ahead(sender)
        self.store_for(part_id).meta.update({"on_node": sender, PART_KEY: part})
        return True

    async def _part_runs(
        self, msg: AppMessage, part_id: str, body: Mapping[str, Any]
    ) -> dict[str, Any]:
        """Take the runs that a machine recorded of a session after another one had it.

        They are gathered in a part of their own, which begins with the first of them.
        The machine may have the session again by then.
        """
        session_id, sender = body.get("of"), msg.sender_node
        if not is_file_name(session_id) or is_part(session_id):
            return {"runs": None, "kept": False}
        if session_id in self._handed_to:
            told = f"the session {session_id!r} is being resumed elsewhere"
            return {"error": {"kind": "unsettled", "message": told}}
        begun = self.path_of(part_id).exists()
        if not self._had(session_id, sender) or (
            begun and not self._is_from(part_id, sender)
        ):
            return {"runs": None, "kept": False}
        if msg.type == "runs":
            path = self.path_of(session_id)
            missing = await asyncio.to_thread(runs_missing, path, body)
            if not begun:
                return {"runs": missing, "ends": [[0, ""]] * len(missing)}
            gathered = await self._runs.handle(msg.type, part_id, body)
            both = zip(missing, gathered["runs"])
            runs = [HELD if HELD in one else MISSING for one in both]
            return {"runs": runs, "ends": gathered["ends"]}
        if not begun:
            part = {"id": branch_of(part_id), "session_id": session_id}
            part["machine"] = sender
            self.store_for(part_id).meta.update({"on_node": sender, PART_KEY: part})
        return await self._runs.handle(msg.type, part_id, body)

    def _part_done(self, part_id: str, sender: str) -> dict[str, Any]:
        """Save that a part is complete, and tell of it. One that is gone was taken."""
        if not is_part(part_id):
            return {"ok": False}
        if self._is_from(part_id, sender):
            store = self.store_for(part_id)
            store.meta[COMPLETE_KEY] = True
            store.checkpoint()
            self.release(part_id)
            self.on_part(part_id)
        return {"ok": True}


__all__ = ["MirrorPartsMixin"]
