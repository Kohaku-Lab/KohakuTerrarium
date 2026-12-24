"""Exact values of an earlier summary that a new one left out, as a short list."""

import re

from kohakuterrarium.core.compact.text import extract_message_text
from kohakuterrarium.core.compact.words import without_words
from kohakuterrarium.core.conversation.locator import is_summary_message
from kohakuterrarium.core.conversation.text_size import text_tokens
from kohakuterrarium.core.memory.compaction import without_notes

CARRIED = "### Carried Over"
CARRIED_NOTE = (
    "From the earlier summary, word for word. Where anything newer says otherwise, "
    "the newer holds."
)

# Sections that repeat the others or only name what was looked at.
_REPEATS = frozenset({"current goal", "files modified", "keywords"})
# Sections in which a path alone is no fact.
_PATHS_ASIDE = frozenset({"progress", "key sentences"})
# The same fact often stands in several sections; it is taken from here first.
_FIRST = "key facts"
_LONG_LINE = 240

_TITLE = "[Previous context summary (compact round "
_HEADING_RE = re.compile(r"#{1,6}\s+(.+)")
_MARK_RE = re.compile(r"(?:[-*]|\d+\.)\s+(?:\[[A-Z ]+\]\s*)?")
_WORD_RE = re.compile(r"`([^`\n]{2,80})`|([A-Za-z0-9_~./\\][\w.:/\\@#~+-]*)", re.ASCII)
_FILE_RE = re.compile(
    r".*\w[/\\.]\w+\.[A-Za-z]\w{0,4}|[\w-]{2,}\.[a-z]\w{1,4}", re.ASCII
)
_THOUSANDS_RE = re.compile(r"(?<=\d),(?=\d{3}(?!\d))")


def _plain(text: str) -> str:
    return _THOUSANDS_RE.sub("", text.replace("*", ""))


def _is_exact(word: str, paths: bool) -> bool:
    if any(char.isdigit() for char in word):
        return not (word.isdigit() and len(word) < 3)
    rooted = len(word) > 2 and word[0] in "/~\\" or word[1:3] in (":\\", ":/")
    return "@" in word[1:] or paths and (rooted or bool(_FILE_RE.fullmatch(word)))


def exact_values(text: str, *, paths: bool = True) -> list[str]:
    """Numbers, codes, dates, addresses, paths and quoted code in ``text``, each once."""
    found = []
    for quoted, word in _WORD_RE.findall(_plain(text)):
        value = quoted.strip() or word.rstrip(".:/\\-")
        if _is_exact(value, paths) or paths and " " in quoted.strip():
            found.append(value)
    return list(dict.fromkeys(found))


def _holds(text: str, value: str) -> bool:
    """Whether ``value`` stands in ``text``, not only as part of a longer one."""
    if value not in text:
        return False
    whole = rf"(?<![A-Za-z0-9_]){re.escape(value)}(?![A-Za-z0-9_]|[.,]\d)"
    return bool(re.search(whole, text))


def _facts(summary: str) -> list[tuple[str, bool]]:
    """What a summary states, key facts first, and whether a path counts there."""
    heading, first, others = "", [], []
    for line in summary.splitlines():
        line = line.strip()
        if found := _HEADING_RE.match(line):
            heading = found.group(1).strip().lower()
            continue
        if not line or line == CARRIED_NOTE or heading in _REPEATS:
            continue
        if line.startswith(_TITLE):
            continue
        line = _MARK_RE.sub("", line, count=1)
        parts = line.split("; ") if len(line) > _LONG_LINE else [line]
        section = first if heading == _FIRST else others
        section += [(part, heading not in _PATHS_ASIDE) for part in parts]
    return first + others


def earlier_summary(messages: list) -> str:
    """The summaries among ``messages`` as written, without what was put behind them."""
    return "\n\n".join(
        without_words(extract_message_text(message))
        for message in without_notes(messages)
        if is_summary_message(message)
    )


def left_out(earlier: str, summary: str) -> list[str]:
    """The facts of ``earlier`` with an exact value that ``summary`` does not have."""
    known, facts = _plain(summary), []
    for fact, paths in _facts(earlier):
        if not all(_holds(known, value) for value in exact_values(fact, paths=paths)):
            facts.append(fact)
            known += "\n" + _plain(fact)
    return facts


def carry_over(earlier: str, summary: str, budget: int) -> str:
    """``summary`` with the facts it left out of ``earlier`` behind it.

    The list takes at most ``budget`` tokens; a fact that does not fit is left out.
    """
    start = block = f"\n\n{CARRIED}\n{CARRIED_NOTE}"
    for fact in left_out(earlier, summary):
        longer = f"{block}\n- {fact}"
        if text_tokens(longer) <= budget:
            block = longer
    return summary if block == start else summary.rstrip() + block
