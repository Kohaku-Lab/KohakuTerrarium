"""Notes as the text a model reads."""

from collections.abc import Iterable, Mapping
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

# How the block behind a summary begins, in every version of its text.
AT_THIS_POINT = "[Your memory at this point"
AFTER_SUMMARY = (
    f"{AT_THIS_POINT}: your notes, word for word. A note says what held when it was "
    "written, and an edit renews only the words it replaced. Where the summary above "
    "or a message below tells of a later change, the change holds: use it and correct "
    "the note. What did not change since is exact in the note.]"
)
PLAIN = (
    "[Your memory: your notes, word for word. A note says what held when it was "
    "written; what you learn later holds over it.]"
)
AS_IT_STANDS = "[Your memory as it stands, word for word.]"
END = "[End of memory]"

# Turns since a note was written as a whole, and since its last change.
Age = tuple[int | None, int]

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


def _turn(back: int) -> str:
    if not back:
        return "in the last turn summarized"
    return f"{back} turn{'s' if back > 1 else ''} before the last one summarized"


def age_words(age: Age) -> str:
    """How old a note behind a summary is, counted from where the summary ends."""
    whole, last = age
    if whole == last:
        return f"written {_turn(last)}"
    written = f"written {_turn(whole)}, " if whole is not None else ""
    return f"{written}edited {_turn(last)}"


def _title(note: NoteChange, age: Age | None = None) -> str:
    facts = [age_words(age)] if age is not None else []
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
    ages: Mapping[str, Age] | None = None,
) -> tuple[str, list[NoteChange]]:
    """The notes to attach, the newest first, and those among them that are whole.

    Notes are whole while ``budget`` tokens last. The first that does not fit
    comes by its beginning, the others by name and first line. Those of the
    ``team`` follow, and the ``kept`` ones come last and take half at most.
    ``ages`` has the age of notes by the id of their last change.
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
        title = _title(note, (ages or {}).get(note.id))
        if size <= left:
            shown.append(f"{title}\n{text}")
            whole.append(note)
            left -= size
        elif left >= _MIN_BEGINNING_TOKENS:
            start = _beginning(text, left)
            shown.append(
                f"{title}\n{start}\n[The first {len(start)} of {len(text)} "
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
