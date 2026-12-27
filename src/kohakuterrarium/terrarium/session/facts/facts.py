"""What a joined or split session says of itself, written into its new file.

Each fact stands alone: one that cannot be written keeps none of the others back, and
the user is told in the session which are missing.
"""

import time
from collections.abc import Callable, Mapping, Sequence
from typing import Any

from kohakuterrarium.core.conversation.file_note import FACTS_MISSING
from kohakuterrarium.core.recovery.budget import tell_note
from kohakuterrarium.session.machines.holder import TEAM_WAS_KEY
from kohakuterrarium.session.own.parts import (
    OWN_PARTS,
    comes_from_elsewhere,
    is_from_here,
    keep_seals,
    share_seals,
)
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.identity import new_conversation_id
from kohakuterrarium.session.store.owners import OWNERS_KEY, add_owners, owners_of
from kohakuterrarium.terrarium.graph.manifest import ELSEWHERE_KEY, LEFT_KEY
from kohakuterrarium.terrarium.session.facts.renamed_guards import renamed_guards
from kohakuterrarium.terrarium.session.own_order import (
    ORDER_KEY,
    joined_order,
    order_in,
)
from kohakuterrarium.utils.file.computer import computer_refusal
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# What a session needs to be opened again, besides its team.
_SETTINGS = (
    "config_type",
    "config_path",
    "config_snapshot",
    "pwd",
    "created_at",
    "hostname",
    "python_version",
    "terrarium_name",
    "terrarium_channels",
    "terrarium_creatures",
    "viewer_default_agent",
    OWNERS_KEY,
    LEFT_KEY,
    ELSEWHERE_KEY,
    TEAM_WAS_KEY,
    ORDER_KEY,
    OWN_PARTS,
)
# The words for a missing fact go by these.
ORIGIN = "origin"
SETTINGS = "settings"
OWNERS = "owners"
TEAM = "team"
STARTER = "starter"
TRUST = "trust"

# By source store, the record keys that change in the new one.
Renames = Mapping[SessionStore, Mapping[str, str]]


class Facts:
    """The facts of one file, and which of them could not be written."""

    def __init__(self, store: SessionStore) -> None:
        self._store = store
        self.missing: list[str] = []
        self._why = ""

    def write(self, what: str, step: Callable[[], None]) -> bool:
        """Do ``step``, which writes the fact ``what``; whether that worked."""
        try:
            step()
        except Exception as exc:
            logger.error(
                "Fact of a joined or split session not written",
                fact=what,
                path=str(self._store.path),
                exc_info=True,
            )
            if what not in self.missing:
                self.missing.append(what)
            self._why = self._why or self._said(exc)
            return False
        return True

    def _said(self, error: Exception) -> str:
        said = computer_refusal(error, self._store.path)
        return str(said or f"{type(error).__name__}: {error}")

    def begin(self) -> None:
        """The file is a session of its own."""

        def begin() -> None:
            self._store.meta["session_id"] = self._store.session_id

        self.write(ORIGIN, begin)

    def inherit(self, sources: Sequence[Any], *, new_identity: bool = False) -> None:
        """It is opened as the first of ``sources`` that says how."""
        for source in sources:
            if meta := self._read(SETTINGS, source):
                break
        else:
            return
        for key in _SETTINGS:
            if meta.get(key) not in (None, "", {}, []):
                self.write(SETTINGS, lambda key=key: self._set(key, meta[key]))
        self.write(SETTINGS, lambda: self._go_on(meta, new_identity))

    def join(
        self, sources: Sequence[Any], renames: Renames, *, with_theirs: bool = False
    ) -> None:
        """All of ``sources`` are in it now; ``with_theirs`` what they descend from too."""
        parents: list[str] = []
        for source in sources:
            meta = self._read(ORIGIN, source)
            theirs = meta.get("parent_session_ids") if with_theirs else None
            found = [*(theirs or ()), meta.get("session_id")]
            parents += [str(one) for one in found if one]
        self._descends(list(dict.fromkeys(parents)), "merged_at")
        self.write(OWNERS, lambda: self._join_owners(sources))
        self.write(TEAM, lambda: self._join_left(sources))
        self.write(TEAM, lambda: self._join_guests(sources))
        self.write(TEAM, lambda: self._join_orders(sources))
        self.write(STARTER, lambda: self._join_starters(sources))
        self._trust(lambda: self._join_parts(sources, renames))

    def split_from(self, source: Any) -> None:
        """It holds one part of the team of ``source``."""
        meta = self._read(ORIGIN, source)
        parent = meta.get("session_id")
        self._descends([str(parent)] if parent else [], "split_at")
        if meta.get("started_by"):
            self.write(STARTER, lambda: self._set("started_by", meta["started_by"]))
        self._trust(lambda: keep_seals(self._store, source.path))

    def tell(self, agent: Any) -> None:
        """Say in the session of ``agent`` what is missing."""
        note = {"kind": FACTS_MISSING, "missing": self.missing, "error": self._why}
        tell_note(agent.output_router, note)

    def _set(self, key: str, value: Any) -> None:
        self._store.meta[key] = value

    def _read(self, what: str, source: Any) -> dict[str, Any]:
        found: dict[str, Any] = {}
        self.write(what, lambda: found.update(source.load_meta()))
        return found

    def _descends(self, parents: list[str], when: str) -> None:
        self.write(ORIGIN, lambda: self._set("parent_session_ids", parents))
        self.write(ORIGIN, lambda: self._set(when, time.time()))

    def _trust(self, step: Callable[[], None]) -> None:
        """Write what the user allowed; without it the session has to ask again."""
        if not self.write(TRUST, step):
            self.write(TRUST, lambda: delete_meta(self._store, OWN_PARTS))

    def _go_on(self, meta: Mapping[str, Any], new_identity: bool) -> None:
        """Open or closed as before; a part of an open one is a conversation of its own."""
        own, is_open = self._store.meta, bool(meta.get("conversation_open", False))
        own["conversation_open"] = is_open
        existing = str(meta.get("conversation_id") or "")
        if is_open and (new_identity or not existing):
            own["conversation_id"] = new_conversation_id()
        elif existing:
            own["conversation_id"] = existing
        own["status"] = str(meta.get("status") or "running")
        if meta.get("last_active"):
            own["last_active"] = meta["last_active"]

    def _join_owners(self, sources: Sequence[Any]) -> None:
        add_owners(
            self._store, [one for each in sources for one in owners_of(each.meta)]
        )

    def _join_left(self, sources: Sequence[Any]) -> None:
        """Who left any of the sessions, and who worked at another computer in one."""
        for key in (LEFT_KEY, ELSEWHERE_KEY):
            known: dict[str, Any] = {}
            for source in sources:
                known |= source.meta.get(key) or {}
            if known:
                self._set(key, known)

    def _join_guests(self, sources: Sequence[Any]) -> None:
        """The agents outside KT find it, also those that are away just now."""
        for source in sources:
            self._store.note_guests(source.guests_noted())

    def _join_orders(self, sources: Sequence[Any]) -> None:
        """The lists of the first stand as the user had them, those of the others behind."""
        joined = joined_order([order_in(source.meta) for source in sources])
        if any(joined.values()):
            self._set(ORDER_KEY, joined)

    def _join_starters(self, sources: Sequence[Any]) -> None:
        """A manager started it only if it started every part."""
        marks = [source.meta.get("started_by") or {} for source in sources]
        if all(marks) and len({(mark["kind"], mark["id"]) for mark in marks}) == 1:
            seen = [creature for mark in marks for creature in mark.get("seen") or []]
            self._set("started_by", {**marks[0], "seen": list(dict.fromkeys(seen))})
        else:
            delete_meta(self._store, "started_by")

    def _join_parts(self, sources: Sequence[Any], renames: Renames) -> None:
        """It knows the parts that any of the sessions knew.

        With one from elsewhere in it, it is one from elsewhere too.
        """
        from_here = all([is_from_here(source) for source in sources])
        for source in sources:
            changed = renamed_guards(source, sources, renames.get(source, {}))
            share_seals(source, self._store, changed)
        if not from_here:
            comes_from_elsewhere(self._store)


def delete_meta(store: Any, key: str) -> None:
    """Take ``key`` out of the metadata of a session, if it is there."""
    meta = store.meta
    if hasattr(meta, "exists") and hasattr(meta, "delete"):
        if meta.exists(key):
            meta.delete(key)
        return
    try:
        del meta[key]
    except (KeyError, TypeError):
        pass


__all__ = ["Facts", "TEAM", "delete_meta"]
