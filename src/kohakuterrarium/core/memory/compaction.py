"""Put the notes behind a compaction summary, and take them out again."""

from collections.abc import Iterable, Mapping
from copy import copy
from dataclasses import dataclass
from typing import Any

from kohakuterrarium.core.conversation.text_size import text_tokens
from kohakuterrarium.core.memory.model import KEPT, TEAM, NoteChange, Pair
from kohakuterrarium.core.memory.render import (
    AFTER_SUMMARY,
    AT_THIS_POINT,
    block_budget,
    render_block,
)
from kohakuterrarium.core.memory.store import notes_of
from kohakuterrarium.core.memory.where import shared_places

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
    and every summary those of the team and the kept ones, which follow no turn.
    """
    notes = notes_of(agent)
    if notes is None:
        return NotedSummary(summary)
    pairs = {(int(t), int(b)) for t, b in source_path} if source_path else None
    shown, shared = notes.at(pairs).values(), shared_notes(agent)
    ages = {note.id: age for note in shown if (age := notes.age(note, pairs))}
    block, whole = render_block(
        shown, block_budget(window), AFTER_SUMMARY, **shared, ages=ages
    )
    if not block:
        return NotedSummary(summary)
    added = _JOINT + block
    pair = max(pairs) if pairs else notes.now()
    named = tuple(note for note in (*shown, *all_of(shared)) if note not in whole)
    return NotedSummary(summary + added, len(added), tuple(whole), named, pair)


def shared_notes(agent: Any) -> dict[str, list[NoteChange]]:
    """The notes of the team and the kept ones as last read, the oldest first."""
    places = shared_places(agent)
    return {
        place: list(places[place].current().values()) if place in places else []
        for place in (TEAM, KEPT)
    }


def all_of(shared: dict[str, list[NoteChange]]) -> list[NoteChange]:
    return [note for notes in shared.values() for note in notes]


def notes_reserve(agent: Any, window: int) -> int:
    """Tokens the notes will add behind the next summary, at most."""
    notes = notes_of(agent)
    if notes is None:
        return 0
    attached = [*notes.current().values(), *all_of(shared_notes(agent))]
    size = sum(text_tokens(note.text or "") + 20 for note in attached)
    return min(size, block_budget(window))


def without_notes(messages: list) -> list:
    """``messages`` with the notes taken out of earlier summaries, as copies."""
    return [_without(message) for message in messages]


def without_block(text: str, added: Any) -> str:
    """A summary without the ``added`` characters of notes behind it, if they are there."""
    if type(added) is not int or added <= 0:
        return text
    if not text[-added:].startswith(_JOINT + AT_THIS_POINT):
        return text
    return text[:-added]


def _without(message: Any) -> Any:
    metadata = getattr(message, "metadata", None)
    added = metadata.get(NOTES_CHARS) if isinstance(metadata, Mapping) else None
    content = getattr(message, "content", None)
    if not isinstance(content, str):
        return message
    summary = without_block(content, added)
    if summary == content:
        return message
    shorter = copy(message)
    shorter.content = summary
    return shorter
