"""One creature's pearls as its tools and its user change them."""

import asyncio
from dataclasses import dataclass, field, replace
from typing import Any

from kohakuterrarium.session.conversation.continuation import selected_branch_view
from kohakuterrarium.session.pearls.read import (
    find_pearl,
    is_deleted,
    session_pearls,
)
from kohakuterrarium.session.pearls.record import (
    IMAGE_TYPES,
    PICTURES,
    publish_version,
)


@dataclass(frozen=True)
class KeptVersion:
    """One version of a pearl with its content; ``latest`` is the newest number."""

    pearl_id: str
    kind: str
    title: str
    number: int
    latest: int
    content: bytes
    ids: tuple[str, ...]
    creature: str
    made_by: str = "creature"
    by: str = ""
    artifact: str = ""
    media_type: str = ""
    surface: str = "canvas"
    data: Any = None
    allowed_hosts: tuple[str, ...] = field(default=())

    @property
    def text(self) -> str:
        return self.content.decode("utf-8", errors="replace")

    @property
    def has_text(self) -> bool:
        """Whether its content is text that a creature reads and edits."""
        return self.kind not in PICTURES or self.media_type == IMAGE_TYPES["svg"]

    @property
    def who(self) -> str:
        """Who made this version, as a creature reads it."""
        return "the user" if self.made_by == "user" else self.by or self.creature


class PearlBook:
    """Read a creature's pearls and add versions to them.

    Whoever changes a pearl holds :attr:`lock` from reading its newest version
    until the next one is added. A version the session does not record is held
    in memory, only the newest of each pearl.
    """

    def __init__(self, agent: Any) -> None:
        self._agent = agent
        self._held: dict[str, KeptVersion] = {}
        self.lock = asyncio.Lock()

    @property
    def creature(self) -> str:
        """The name the creature's own pearls are recorded under."""
        return str(getattr(getattr(self._agent, "config", None), "name", "") or "")

    @property
    def store(self) -> Any:
        """The session that keeps the versions, or ``None``."""
        store = getattr(self._agent, "session_store", None)
        return store if hasattr(store, "event_digest") else None

    async def version(
        self, pearl_id: str, number: int | None = None
    ) -> KeptVersion | None:
        """The newest version of a pearl of the session, or the one with ``number``."""
        held = self._held.get(pearl_id)
        if held is not None:
            return held if number in (None, held.number) else None
        store = self.store
        if store is None:
            return None
        view = selected_branch_view(self._agent)
        found = await store.run(
            find_pearl, store, self.creature, pearl_id, number, view
        )
        if found is None:
            return None
        creature, pearl, version, content = found
        return _kept(creature, pearl, version, content)

    async def listing(self) -> list[dict[str, Any]]:
        """Every pearl of the session: id, kind, title, newest number and creature."""
        rows = [
            {
                "pearl_id": held.pearl_id,
                "kind": held.kind,
                "title": held.title,
                "latest": held.number,
                "creature": held.creature,
            }
            for held in self._held.values()
        ]
        store = self.store
        if store is not None:
            view = selected_branch_view(self._agent)
            recorded = await store.run(session_pearls, store, self.creature, view)
            rows += [r for r in recorded if r["pearl_id"] not in self._held]
        return rows

    async def add(self, version: dict[str, Any], content: bytes) -> KeptVersion:
        """Record ``version`` and return it as the pearl's newest one."""
        pearl_id = version["pearl_id"]
        before = self._held.pop(pearl_id, None)
        if version["artifact"]:
            await publish_version(self._agent, version)
            newest = await self.version(pearl_id)
            if newest is not None and version["version_id"] in newest.ids:
                return newest
        before = before or await self.version(pearl_id)
        number = before.number + 1 if before is not None else 1
        kept = KeptVersion(
            pearl_id=pearl_id,
            kind=version["kind"],
            title=version["title"],
            number=number,
            latest=number,
            content=content,
            ids=(version["version_id"],),
            creature=self.creature,
            made_by=version["made_by"],
            by=version.get("by") or "",
            artifact=version["artifact"],
            media_type=version["media_type"],
            surface=version.get("surface") or "canvas",
            data=version.get("data"),
            allowed_hosts=tuple(version.get("allowed_hosts") or ()),
        )
        self._held[pearl_id] = kept
        return kept

    def forget(self, pearl_id: str) -> None:
        """Let go of a version held in memory."""
        self._held.pop(pearl_id, None)

    async def missing(self, pearl_id: str, number: int | None = None) -> str:
        """Why :meth:`version` finds no such pearl."""
        store = self.store
        if store is not None and await store.run(
            is_deleted, store, self.creature, pearl_id
        ):
            return f"the user deleted pearl {pearl_id!r}"
        which = f" version {number}" if number is not None else ""
        return f"no pearl with id {pearl_id!r}{which}"

    def rename(self, pearl_id: str, title: str) -> None:
        """Give a version held in memory another title."""
        held = self._held.get(pearl_id)
        if held is not None:
            self._held[pearl_id] = replace(held, title=title)


def _kept(
    creature: str, pearl: dict[str, Any], version: dict[str, Any], content: bytes
) -> KeptVersion:
    latest = pearl["versions"][-1]["number"]
    # A rename alone is no version, so the newest one goes by the pearl's title.
    named = pearl if version["number"] == latest else version
    return KeptVersion(
        pearl_id=pearl["pearl_id"],
        kind=pearl["kind"],
        title=named["title"],
        number=version["number"],
        latest=latest,
        content=content,
        ids=tuple(version["ids"]),
        creature=creature,
        made_by=version["made_by"],
        by=version.get("by") or "",
        artifact=version["artifact"],
        media_type=version["media_type"],
        surface=pearl["surface"],
        data=version.get("data"),
        allowed_hosts=tuple(version.get("allowed_hosts") or ()),
    )


def saved_version(
    store: Any, agent: str, pearl_id: str, number: int | None = None
) -> KeptVersion | None:
    """A version of a pearl of ``agent`` on the branch the session shows.

    It is the newest one without ``number`` (requires blocking).
    """
    found = find_pearl(store, agent, pearl_id, number)
    return _kept(*found) if found and found[0] == agent else None


def pearl_book(agent: Any) -> PearlBook:
    """The one book of ``agent``."""
    held = getattr(agent, "__dict__", {}).get("_pearl_book")
    if held is None:
        held = agent._pearl_book = PearlBook(agent)
    return held


__all__ = ["KeptVersion", "PearlBook", "pearl_book", "saved_version"]
