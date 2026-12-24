"""The words of a pearl that a search looks through, and the part that is shown."""

import re
from collections import Counter, deque
from html.parser import HTMLParser
from itertools import islice
from pathlib import Path

from kohakuterrarium.errors import InvalidRequestError, NotFoundError
from kohakuterrarium.session.store.records.artifacts import resolve_artifact_file

# What is longer is searched up to here only.
MAX_CHARS = 200_000
PASSAGE = 280
# Words this close together are seen at once on a card.
_TOGETHER = 120
# How much of a line may stand before the word that was found in it.
_LEAD = 24
_MAX_HITS = 20_000

_UNSEEN = frozenset({"script", "style", "template", "noscript", "title"})
_WITHIN_A_LINE = frozenset(
    "a abbr b bdi bdo cite code data del dfn em font i ins kbd label mark q s samp "
    "small span strong sub sup time tspan u var wbr".split()
)


class _Seen(HTMLParser):
    """Collects the text of a page that a reader sees, up to a little over the bound."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self._size = 0
        self._unseen = 0

    def handle_starttag(self, tag: str, attrs: list) -> None:
        self._unseen += tag in _UNSEEN
        self._break(tag)

    def handle_startendtag(self, tag: str, attrs: list) -> None:
        self._break(tag)

    def handle_endtag(self, tag: str) -> None:
        self._unseen -= tag in _UNSEEN and self._unseen > 0
        self._break(tag)

    def handle_data(self, data: str) -> None:
        if not self._unseen and self._size <= MAX_CHARS and (said := data.split()):
            self.parts.append(re.sub(r"\s+", " ", data))
            self._size += sum(map(len, said)) + len(said)

    def _break(self, tag: str) -> None:
        if tag not in _WITHIN_A_LINE:
            self.parts.append("\n")


def seen_text(html: str) -> str:
    """The words a reader of the page sees, one line for each block; no markup."""
    page = _Seen()
    try:
        page.feed(html)
        page.close()
    except AssertionError:
        # Broken markup ends the reading; what stands before it counts.
        pass
    lines = (" ".join(line.split()) for line in "".join(page.parts).split("\n"))
    return "\n".join(line for line in lines if line)


def read_words(folder: Path, kind: str, artifact: str) -> tuple[str, bool] | None:
    """The text of one version, and whether it is longer than what is searched.

    ``None`` while its file is not there.
    """
    try:
        with resolve_artifact_file(folder, artifact).open("rb") as file:
            raw = file.read() if kind == "page" else file.read(MAX_CHARS * 4 + 4)
    except (OSError, NotFoundError, InvalidRequestError):
        return None
    text = raw.decode("utf-8", "ignore")
    text = seen_text(text) if kind == "page" else text
    return text[:MAX_CHARS], len(text) > MAX_CHARS


def passage(text: str, words: list[str]) -> str:
    """The part of ``text`` where the most of ``words`` stand close together.

    It begins with their line, whose indentation goes from every line, or with ``…`` and
    the few words before them.
    """
    at = _closest(text, words)
    start = text.rfind("\n", 0, at) + 1
    indented = re.compile(r"[ \t]*").match(text, start, at).end() - start
    if at - start - indented <= _LEAD:
        shown = text[start : start + PASSAGE]
        return (
            re.sub(rf"^[ \t]{{1,{indented}}}", "", shown, flags=re.M)
            if indented
            else shown
        )
    space = text.rfind(" ", at - _LEAD, at - _LEAD // 2)
    start = space + 1 if space >= 0 else at - _LEAD // 2
    return "…" + text[start : start + PASSAGE]


def _closest(text: str, words: list[str]) -> int:
    """Where the first place begins that has the most different ``words``.

    A place with parts of words counts only when it has more of them.
    """
    any_word = "|".join(map(re.escape, sorted(set(words), key=len, reverse=True)))
    whole, at = _densest(text, rf"(?<![a-z0-9])(?:{any_word})")
    if whole == len(set(words)):
        return at
    parts, at_part = _densest(text, any_word)
    return at_part if parts > whole else at


def _densest(text: str, words: str) -> tuple[int, int]:
    """How many different ``words``, a pattern, stand together at most, and where first."""
    found = re.compile(words, re.IGNORECASE)
    near: deque[tuple[int, str]] = deque()
    held: Counter[str] = Counter()
    best, at = 0, 0
    for hit in islice(found.finditer(text), _MAX_HITS):
        word = hit[0].casefold()
        near.append((hit.start(), word))
        held[word] += 1
        while hit.start() - near[0][0] > _TOGETHER or held[near[0][1]] > 1:
            held[near.popleft()[1]] -= 1
        if (count := sum(map(bool, held.values()))) > best:
            best, at = count, near[0][0]
    return best, at


__all__ = ["MAX_CHARS", "passage", "read_words", "seen_text"]
