"""The ``conversation`` table of a session file, in the form the file stores it."""

from collections.abc import Iterator
from itertools import islice
from typing import Any

from kohakuterrarium.session.store.lifecycle.marker import format_marker
from kohakuterrarium.session.store.records.conversation.segments import Segments
from kohakuterrarium.session.vault.io import key_text, scan_keys

# First session format whose conversations are segments instead of whole rows.
SEGMENTS_SINCE = 4
_MISSING = object()


class ConversationTable:
    """The latest conversation of each agent, read and written like a KVault table.

    A file keeps the form it was made in. One without a format marker holds
    segments, unless whole conversations were already saved in it.
    """

    def __init__(self, whole: Any, messages: Any, meta: Any) -> None:
        self.raw = whole
        self._messages = messages
        self._meta = meta
        self._pieces = Segments(messages)
        # None until the file says which form it has.
        self._whole: bool | None = None

    @property
    def segments(self) -> Segments | None:
        """The file's segments, or None when it stores whole conversations."""
        if self._whole is None:
            self._whole = self._stores_whole()
        return None if self._whole else self._pieces

    def _stores_whole(self) -> bool | None:
        version = format_marker(self._meta)
        if version is not None:
            return version < SEGMENTS_SINCE
        if _has_rows(self._messages):
            return False
        return True if _has_rows(self.raw) else None

    def damaged(self) -> set[str]:
        """Agents whose whole conversation was met damaged."""
        return set(getattr(self.raw, "damaged", ()))

    def has_rows(self) -> bool:
        """Whether anything is saved of any conversation."""
        return _has_rows(self.raw) or _has_rows(self._messages)

    def get(self, agent: Any, default: Any = None) -> Any:
        if (segments := self.segments) is None:
            return self.raw.get(agent, default)
        found = segments.latest(key_text(agent))
        return default if found is None else found

    def __getitem__(self, agent: Any) -> Any:
        found = self.get(agent, _MISSING)
        if found is _MISSING:
            raise KeyError(agent)
        return found

    def __contains__(self, agent: Any) -> bool:
        if (segments := self.segments) is None:
            return agent in self.raw
        return segments.holds(key_text(agent))

    def __setitem__(self, agent: str, messages: Any) -> None:
        """Replace the latest conversation; the checkpoints stay."""
        if (segments := self.segments) is None:
            self.raw[agent] = messages
            return
        recorded = any(row.get("recorded", True) for row in segments.rows(agent))
        segments.save(agent, messages, keep=lambda path: True, recorded=recorded)

    def __delitem__(self, agent: Any) -> None:
        if agent not in self:
            raise KeyError(agent)
        self.delete(key_text(agent))

    def keys(self, prefix: Any = None, **_: Any) -> Iterator[bytes]:
        if (segments := self.segments) is None:
            return iter(scan_keys(self.raw, prefix))
        wanted = "" if prefix is None else key_text(prefix)
        names = [n for n in segments.agents() if n.startswith(wanted)]
        return iter([name.encode() for name in names if segments.holds(name)])

    def delete(self, agent: str) -> None:
        """Drop everything saved of ``agent``, which may be nothing."""
        if (segments := self.segments) is not None:
            segments.remove(agent)
        elif agent in self.raw:
            self.raw.delete(agent)


def _has_rows(table: Any) -> bool:
    return any(True for _ in islice(table.keys(limit=1), 1))
