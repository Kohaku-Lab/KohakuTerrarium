"""Turn what a caller typed into full-text expressions over indexed text.

The full-text tokenizer keeps a run of Chinese, Japanese or Korean characters
as one word. Index text therefore carries a break between such characters, and
the same break inside a quoted phrase matches any part of a sentence.
"""

import re

_BREAK = "\u200b"
_CJK = (
    "\u1100-\u11ff\u3040-\u30ff\u3130-\u318f\u31f0-\u31ff\u3400-\u4dbf"
    "\u4e00-\u9fff\ua960-\ua97f\uac00-\ud7ff\uf900-\ufaff\uff66-\uff9f"
    "\U00020000-\U0003ffff"
)
_CJK_RUN = re.compile(f"[{_CJK}]+")
_QUOTED = re.compile(r'"([^"]+)"|(\S+)')
_WORD = re.compile(r"[^\W_]+")
# English words that say nothing about what a question is after.
_FILLER = frozenset(
    "a an and are as at be been by can could did do does for from had has have how "
    "i in is it its me my of on or our should so that the their them then there "
    "these they this to was we were what when where which who why will with would "
    "you your".split()
)


def _encodable(text: str) -> str:
    try:
        text.encode("utf-8")
    except UnicodeEncodeError:
        return text.encode("utf-8", "replace").decode("utf-8")
    return text


def split_words(text: str) -> str:
    """Index form of a text: a break around every CJK character."""
    if text.isascii():
        return text
    return _CJK_RUN.sub(
        lambda run: _BREAK + _BREAK.join(run[0]) + _BREAK, _encodable(text)
    )


def join_words(text: str) -> str:
    """The readable text behind its index form."""
    return text if text.isascii() else text.replace(_BREAK, "")


def same_text(one: str, other: str) -> bool:
    """Whether two texts have the same index form."""
    return one == other or join_words(_encodable(one)) == join_words(_encodable(other))


def _phrase(text: str) -> str:
    return '"' + split_words(text).replace('"', " ") + '"'


def _chunks(query: str) -> list[str]:
    found = ((m[1] or m[2]) for m in _QUOTED.finditer(query))
    return [chunk for chunk in found if _WORD.search(chunk)]


def _parts(chunk: str) -> list[str]:
    """What is worth finding of one chunk when its whole is not there.

    An identifier stays whole. A CJK run gives its overlapping character
    pairs, which cover the words inside it without a dictionary.
    """
    runs = _CJK_RUN.findall(chunk)
    if not runs:
        return [chunk]
    parts = []
    for run in runs:
        parts.extend(run[i : i + 2] for i in range(max(1, len(run) - 1)))
    parts.extend(
        word for word in _CJK_RUN.sub(" ", chunk).split() if _WORD.search(word)
    )
    return parts


def keyword_expressions(query: str) -> list[str]:
    """Full-text expressions for a query, strictest first.

    The first asks for every word, the second for any telling part of it.
    A query without a word character gives none.
    """
    chunks = _chunks(query)
    if not chunks:
        return []
    every = " AND ".join(dict.fromkeys(map(_phrase, chunks)))
    telling = [c for c in chunks if c.lower().strip("?!.,;:'()") not in _FILLER]
    parts = [part for chunk in telling or chunks for part in _parts(chunk)]
    some = " OR ".join(dict.fromkeys(map(_phrase, parts)))
    return [every] if some == every else [every, some]


def typing_expressions(query: str) -> list[str]:
    """A full-text expression for each word that is being typed: it may go on.

    What stands in quotes is one word. A query without a word character gives none.
    """
    return list(dict.fromkeys(f"{_phrase(chunk)} *" for chunk in _chunks(query)))


def searched_words(query: str) -> list[str]:
    """What :func:`typing_expressions` looks for, as text."""
    return [chunk.casefold() for chunk in dict.fromkeys(_chunks(query))]


def match_position(text: str, query: str) -> int:
    """Where the most telling part of ``query`` starts in ``text``, or -1."""
    chunks = [query.strip(), *sorted(_chunks(query), key=len, reverse=True)]
    parts = [part for chunk in chunks[1:] for part in _parts(chunk)]
    for wanted in dict.fromkeys([*chunks, *parts]):
        wanted = wanted.strip("?!.,;:'()\"")
        if not wanted or wanted.lower() in _FILLER:
            continue
        found = re.search(re.escape(wanted), text, re.IGNORECASE)
        if found:
            return found.start()
    return -1
