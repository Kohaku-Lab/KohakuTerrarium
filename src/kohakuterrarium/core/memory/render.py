"""Notes as the text a model reads."""

from collections.abc import Iterable
from datetime import datetime

from kohakuterrarium.core.conversation.text_size import text_tokens
from kohakuterrarium.core.memory.model import (
    CREATURE,
    EARLIER,
    KEPT,
    OUTSIDE,
    SESSION,
    TEAM,
    USER,
    NoteChange,
)

AFTER_SUMMARY = (
    "[Your memory at this point, word for word. "
    "Where the summary above differs, the memory is right.]"
)
PLAIN = "[Your memory, word for word.]"
END = "[End of memory]"

# Attached after a compaction: this many tokens, or this part of the window.
BLOCK_TOKENS = 2000
BLOCK_WINDOW_PART = 16
KEPT_PART = 2
MANY_NOTES = 100
MAX_NAMED = 40
_MIN_BEGINNING_TOKENS = 400
_LINE_CHARS = 80


def block_budget(window: int) -> int:
    """Tokens of notes to attach for a context window of ``window`` tokens."""
    return min(BLOCK_TOKENS, max(0, window) // BLOCK_WINDOW_PART or BLOCK_TOKENS)


def first_line(text: str) -> str:
    """The first line with words in it, shortened."""
    line = next((line.strip() for line in text.splitlines() if line.strip()), "")
    return line if len(line) <= _LINE_CHARS else f"{line[:_LINE_CHARS]}..."


def author_name(by: str) -> str:
    """Who made a change, in words; empty for the creature itself."""
    if by in (CREATURE, EARLIER):
        return ""
    if by == USER:
        return "the user"
    if by == OUTSIDE:
        return "someone outside KT"
    if by.startswith("subagent:"):
        return f"sub-agent {by.partition(':')[2]}"
    if by.startswith(f"{CREATURE}:"):
        return by.partition(":")[2]
    return "a program"


def _title(note: NoteChange) -> str:
    facts = []
    if note.where == TEAM:
        facts.append("shared with your team")
    if note.where == KEPT:
        facts.append(f"kept since {datetime.fromtimestamp(note.at):%Y-%m-%d}")
    if who := author_name(note.by):
        facts.append(f"last changed by {who}")
    if note.after_web:
        facts.append("written after reading outside pages")
    return f"## {note.name}" + (f" ({', '.join(facts)})" if facts else "")


def _beginning(text: str, tokens: int) -> str:
    """As much of the start of ``text`` as ``tokens`` hold, cut at a line."""
    low, high = 0, len(text)
    while low < high:
        middle = (low + high + 1) // 2
        if text_tokens(text[:middle]) <= tokens:
            low = middle
        else:
            high = middle - 1
    cut = text.rfind("\n", low // 2, low)
    return text[: cut if cut > 0 else low]


def render_block(
    notes: Iterable[NoteChange],
    budget: int,
    head: str,
    *,
    team: Iterable[NoteChange] = (),
    kept: Iterable[NoteChange] = (),
) -> tuple[str, list[NoteChange]]:
    """The notes to attach, the newest first, and those among them that are whole.

    Notes are whole while ``budget`` tokens last. The first that does not fit
    comes by its beginning, the others by name and first line. Those of the
    ``team`` follow, and the ``kept`` ones come last and take half at most.
    """
    left, shown, named = budget, [], []
    whole = []
    count = 0
    own, others = [*list(notes)[::-1], *list(team)[::-1]], list(kept)[::-1]
    for note in [*own, *others]:
        if count == len(own):
            left = min(left, budget // KEPT_PART)
        count += 1
        text = note.text or ""
        size = text_tokens(text)
        if size <= left:
            shown.append(f"{_title(note)}\n{text}")
            whole.append(note)
            left -= size
        elif left >= _MIN_BEGINNING_TOKENS:
            start = _beginning(text, left)
            shown.append(
                f"{_title(note)}\n{start}\n[The first {len(start)} of {len(text)} "
                "characters. Read the note for the rest.]"
            )
            left = 0
        else:
            left = 0
            place = "" if note.where == SESSION else f" ({note.where})"
            named.append(f"- {note.name}{place}: {first_line(text)}")
    if not count:
        return "", []
    parts = [head, *shown]
    if named:
        more = len(named) - MAX_NAMED
        listed = named[:MAX_NAMED] + ([f"- and {more} more"] if more > 0 else [])
        parts.append("Notes to read when needed:\n" + "\n".join(listed))
    if count > MANY_NOTES:
        parts.append(f"There are {count} notes. Delete those no longer needed.")
    return "\n\n".join([*parts, END]), whole


def list_lines(notes: Iterable[NoteChange]) -> str:
    """One line per note for the tool's list, the newest first."""
    lines = []
    for note in reversed(list(notes)):
        changed = datetime.fromtimestamp(note.at).strftime("%Y-%m-%d %H:%M")
        text = note.text or ""
        place = "" if note.where == SESSION else f"{note.where}, "
        size = f"{len(text)} characters"
        lines.append(f"- {note.name} ({place}{size}, {changed}): {first_line(text)}")
    return "\n".join(lines)
