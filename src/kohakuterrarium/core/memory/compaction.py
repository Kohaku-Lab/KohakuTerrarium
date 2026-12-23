"""Put the notes behind a compaction summary, and take them out again."""

from collections.abc import Iterable, Mapping
from copy import copy
from dataclasses import dataclass
from typing import Any

from kohakuterrarium.core.conversation.text_size import text_tokens
from kohakuterrarium.core.memory.model import NoteChange, Pair
from kohakuterrarium.core.memory.render import (
    AFTER_SUMMARY,
    block_budget,
    render_block,
)
from kohakuterrarium.core.memory.kept.notes import kept_of
from kohakuterrarium.core.memory.store import notes_of

# Metadata of a summary message, and field of its event: characters added here.
NOTES_CHARS = "notes_chars"
_JOINT = "\n\n"


@dataclass(frozen=True, slots=True)
class NotedSummary:
    """A summary with the notes behind it, ``added`` characters of them.

    The notes in ``whole`` stand there word for word, those in ``named`` do not.
    """

    text: str
    added: int = 0
    whole: tuple[NoteChange, ...] = ()
    named: tuple[NoteChange, ...] = ()
    pair: Pair | None = None

    def mark_seen(self, agent: Any) -> None:
        """Note that the creature reads the whole notes from now on."""
        if self.added:
            notes_of(agent).mark_seen(self.whole, self.pair)
            notes_of(agent).mark_told(self.named, self.pair)


def with_notes(
    agent: Any, summary: str, source_path: Iterable[Any] | None, window: int
) -> NotedSummary:
    """Put the creature's notes behind ``summary``.

    The notes are those of the turns the summary was written from, so it stays
    true on every branch that contains these turns; later changes stand in the
    messages behind it. A summary of unknown origin gets the notes as they are now,
    and every summary the kept notes, which follow no turn.
    """
    notes = notes_of(agent)
    if notes is None:
        return NotedSummary(summary)
    pairs = {(int(t), int(b)) for t, b in source_path} if source_path else None
    shown, kept = notes.at(pairs).values(), kept_notes(agent)
    block, whole = render_block(shown, block_budget(window), AFTER_SUMMARY, kept)
    if not block:
        return NotedSummary(summary)
    added = _JOINT + block
    pair = max(pairs) if pairs else notes.now()
    named = tuple(note for note in (*shown, *kept) if note not in whole)
    return NotedSummary(summary + added, len(added), tuple(whole), named, pair)


def kept_notes(agent: Any) -> list[NoteChange]:
    """The kept notes of ``agent`` as last read, the oldest first."""
    kept = kept_of(agent)
    return list(kept.current().values()) if kept is not None else []


def notes_reserve(agent: Any, window: int) -> int:
    """Tokens the notes will add behind the next summary, at most."""
    notes = notes_of(agent)
    if notes is None:
        return 0
    attached = [*notes.current().values(), *kept_notes(agent)]
    size = sum(text_tokens(note.text or "") + 20 for note in attached)
    return min(size, block_budget(window))


def without_notes(messages: list) -> list:
    """``messages`` with the notes taken out of earlier summaries, as copies."""
    return [_without(message) for message in messages]


def _without(message: Any) -> Any:
    metadata = getattr(message, "metadata", None)
    added = metadata.get(NOTES_CHARS) if isinstance(metadata, Mapping) else None
    content = getattr(message, "content", None)
    if type(added) is not int or added <= 0 or not isinstance(content, str):
        return message
    if not content[-added:].startswith(_JOINT + AFTER_SUMMARY):
        return message
    shorter = copy(message)
    shorter.content = content[:-added]
    return shorter
