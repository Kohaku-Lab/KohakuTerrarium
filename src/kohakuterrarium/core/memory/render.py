"""Notes as the text a model reads."""

import time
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
    "written, and an edit renews only the words it replaced. What you learn later holds "
    "over it, and of two notes that disagree the later one: correct or delete the "
    "other.]"
)
END = "[End of memory]"

# Turns since a note was written as a whole, and since its last change.
Age = tuple[int | None, int]

# Attached after a compaction: this many tokens, or this part of the window.
BLOCK_TOKENS = 2000
BLOCK_WINDOW_PART = 16
KEPT_PART = 2
MANY_NOTES = 100
MAX_NAMED = 40
# Characters of names that stand behind those with a line of their own.
_MORE_NAMES = 2000
# What one answer shows of a note, or of the list of them.
READ_TOKENS = 8000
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
        return "someone who opened its file"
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


def _day(at: float) -> str:
    return f"{datetime.fromtimestamp(at):%Y-%m-%d}" if at > 0 else ""


def date_of(note: NoteChange) -> str:
    """The day of the last change, empty when nobody knows it.

    An edit leaves most words as old as they were, so both days are there then.
    """
    whole, last = _day(note.written), _day(note.at)
    return f"{whole}, edited {last}" if whole and whole != last else last


def _ago(turns: int) -> str:
    return f"{turns} turn{'s' if turns > 1 else ''} ago"


def told_age(note: NoteChange, age: Age | None) -> str:
    """How old a note is that was just read; empty for one of this turn."""
    whole, last = age or (None, 0)
    today, day, who = _day(time.time()), _day(note.at), author_name(note.by)
    old = [
        _ago(last) if last else "",
        f"on {day}" if day not in ("", today) else "",
    ]
    if not any(old):
        return ""
    changed = filter(None, (*old, who and f"by {who}"))
    since = _day(note.written)
    written = _ago(whole) if last and whole not in (None, last) else ""
    if since and since != day:
        written = f"on {since}"
    facts = [f"written {written}"] if written else []
    facts.append(f"last changed {' '.join(changed)}")
    return f"[This note: {', '.join(facts)}. What was said since holds over it.]"


def _title(note: NoteChange, age: Age | None = None) -> str:
    facts = [age_words(age)] if age is not None else []
    if note.where == TEAM:
        facts.append("shared with your team")
    if note.where == KEPT:
        facts.append("kept")
    dated = age is None and note.where != SESSION
    day, who = date_of(note) if dated else "", author_name(note.by)
    if day or who:
        verb = "written" if "edited" in day else "last changed"
        facts.append(" ".join(filter(None, (verb, day, who and f"by {who}"))))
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
    ``team`` follow. The ``kept`` ones come last and take half at most: what a
    person wrote first, and a long one only when the short ones leave room.
    ``ages`` has the age of notes by the id of their last change.
    """
    ages = ages or {}
    own = [*list(notes)[::-1], *list(team)[::-1]]
    others = sorted(list(kept)[::-1], key=lambda n: n.by not in (USER, OUTSIDE))
    if not own and not others:
        return "", []
    left, shown, whole, named = budget, [], [], []
    for note in own:
        size = text_tokens(note.text or "")
        if size <= left:
            shown.append(_in_full(note, ages))
            whole.append(note)
            left -= size
            continue
        if left >= _MIN_BEGINNING_TOKENS:
            shown.append(_in_part(note, ages, left))
        else:
            named.append(note)
        left = 0
    left = min(left, budget // KEPT_PART)
    long = []
    for note in others:
        size = text_tokens(note.text or "")
        if size <= left:
            shown.append(_in_full(note, ages))
            whole.append(note)
            left -= size
        else:
            long.append(note)
    if long and left >= _MIN_BEGINNING_TOKENS:
        shown.append(_in_part(long.pop(0), ages, left))
    named += long
    parts = [head, *shown]
    if named:
        parts.append("Notes to read when needed:\n" + "\n".join(_named(named)))
    if len(own) + len(others) > MANY_NOTES:
        count = len(own) + len(others)
        parts.append(f"There are {count} notes. Delete those no longer needed.")
    if others:
        # What a date means later, when this stands far back in the conversation.
        parts.append(
            f"(Put together on {datetime.fromtimestamp(time.time()):%Y-%m-%d}.)"
        )
    return "\n\n".join([*parts, END]), whole


def _in_full(note: NoteChange, ages: Mapping[str, Age]) -> str:
    return f"{_title(note, ages.get(note.id))}\n{note.text}"


def _in_part(note: NoteChange, ages: Mapping[str, Age], tokens: int) -> str:
    text = note.text or ""
    start = _beginning(text, tokens)
    return (
        f"{_title(note, ages.get(note.id))}\n{start}\n[The first {len(start)} of "
        f"{len(text)} characters. Read the note for the rest.]"
    )


def _named(notes: list[NoteChange]) -> list[str]:
    """A line for each of the first notes, and the names of the others."""
    lines = [note_line(note) for note in notes[:MAX_NAMED]]
    names = [note.name for note in notes[MAX_NAMED:]]
    while sum(len(name) + 2 for name in names) > _MORE_NAMES:
        names = names[: len(names) * 3 // 4]
    if (more := len(notes) - MAX_NAMED - len(names)) > 0:
        names.append(f"and {more} more")
    return [*lines, *([f"- {', '.join(names)}"] if names else [])]


def note_line(note: NoteChange) -> str:
    """One line that says what a note is about, and how old a shared one is."""
    facts = ", ".join(filter(None, (note.where, date_of(note))))
    place = "" if note.where == SESSION else f" ({facts})"
    return f"- {note.name}{place}: {first_line(note.text or '')}"


def excerpt(text: str, line: int = 1) -> str:
    """``text`` from ``line`` on, as much as one answer shows, and how to go on."""
    lines = text.split("\n")
    first = min(max(line, 1), len(lines))
    rest = "\n".join(lines[first - 1 :])
    if first == 1 and text_tokens(rest) <= READ_TOKENS:
        return text
    if text_tokens(rest) > READ_TOKENS:
        rest = _beginning(rest, READ_TOKENS)
    last = first + rest.count("\n")
    said = f"[Lines {first}-{last} of {len(lines)}."
    if len(rest.rpartition("\n")[2]) < len(lines[last - 1]):
        said += f" Line {last} is cut: find shows the part of it with your words."
    if last < len(lines):
        said += f" Read on with line {last + 1}, or look for words with find."
    return f"{rest}\n{said}]"


def find_lines(notes: Iterable[NoteChange], words: str) -> str:
    """The lines of ``notes``, the newest first, that have all ``words`` in them.

    A name counts as a line; without such a line those with one of the words.
    """
    wanted = words.casefold().split()
    found: list[list[str]] = [[], []]
    for note in reversed(list(notes)):
        lines = [note.name, *(note.text or "").split("\n")]
        hits: list[list[str]] = [[], []]
        for number, line in enumerate(lines):
            there = [word in line.casefold() for word in wanted]
            if any(there):
                where = f"line {number}: {_around(line, wanted)}"
                hits[not all(there)].append(where if number else "in its name")
        for kind, some in enumerate(hits):
            if some:
                date = ", ".join(filter(None, (note.where, date_of(note))))
                found[kind] += [f"- {note.name} ({date}), {hit}" for hit in some]
    best = found[0] or found[1]
    more = len(best) - MAX_NAMED
    return "\n".join([*best[:MAX_NAMED], *([f"- and {more} more"] if more > 0 else [])])


def _around(line: str, words: list[str]) -> str:
    """The part of a long line in which the first of ``words`` stands."""
    line = line.strip()
    if len(line) <= _LINE_CHARS * 3:
        return line
    at = min(i for word in words if (i := line.casefold().find(word)) >= 0)
    start = max(0, at - _LINE_CHARS)
    return f"{'...' if start else ''}{line[start : start + _LINE_CHARS * 3]}..."


def list_lines(notes: Iterable[NoteChange]) -> str:
    """One line per note for the tool's list, the newest first."""
    lines: list[str] = []
    for note in reversed(list(notes)):
        changed = datetime.fromtimestamp(note.at).strftime("%Y-%m-%d %H:%M")
        text = note.text or ""
        place = "" if note.where == SESSION else f"{note.where}, "
        size = f"{len(text)} characters"
        lines.append(f"- {note.name} ({place}{size}, {changed}): {first_line(text)}")
    return excerpt("\n".join(lines))
