"""The ``conversation`` table of a session file, in the form the file stores it."""

from collections.abc import Iterator
from contextlib import suppress
from itertools import islice
from typing import Any

from kohakuterrarium.session.store.lifecycle.marker import format_marker
from kohakuterrarium.session.store.records.conversation.lines import (
    LineLostError,
    Lines,
)
from kohakuterrarium.session.store.records.conversation.segments import Segments
from kohakuterrarium.session.vault.io import key_text, scan_keys

# First session format whose conversations are segments instead of whole rows.
SEGMENTS_SINCE = 4
_MISSING = object()


class ConversationTable:
    """The conversation that each creature had last, read like a KVault table.

    It is what the newest of its rows says. Without rows it is what an earlier KT saved
    in one piece, in the form the file was made in; a file without a format marker holds
    segments, unless whole conversations were already saved in it.
    """

    def __init__(self, whole: Any, messages: Any, meta: Any) -> None:
        self.raw = whole
        self.lines = Lines(messages)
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

    def get(self, agent: Any, default: Any = None) -> Any:
        with suppress(LineLostError):
            if (line := self.lines.read(key_text(agent))) is not None:
                return line.messages
        return self.whole(agent, default)

    def whole(self, agent: Any, default: Any = None) -> Any:
        """What was saved of ``agent`` in one piece."""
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
        name = key_text(agent)
        return self.lines.last(name) > 0 or name in self.whole_agents()

    def __setitem__(self, agent: str, messages: Any) -> None:
        """Replace the conversation in a file that has them whole."""
        self.raw[agent] = messages

    def keys(self, prefix: Any = None, **_: Any) -> Iterator[bytes]:
        wanted = "" if prefix is None else key_text(prefix)
        names = dict.fromkeys([*self.lines.agents(), *self.whole_agents()])
        return iter([name.encode() for name in names if name.startswith(wanted)])

    def whole_agents(self) -> list[str]:
        """Those who have a conversation in one piece."""
        if (segments := self.segments) is None:
            return list(map(key_text, scan_keys(self.raw)))
        return [name for name in segments.agents() if segments.holds(name)]

    def delete_whole(self, agent: str) -> None:
        """Drop what was saved of ``agent`` in one piece, which may be nothing."""
        if (segments := self.segments) is not None:
            segments.remove(agent)
        elif agent in self.raw:
            self.raw.delete(agent)


def _has_rows(table: Any) -> bool:
    return any(True for _ in islice(table.keys(limit=1), 1))
