"""Put the codes of an app in the place of tokens such as ``:wave:`` in a text."""

import math
import re
from collections.abc import Callable, Iterable, Mapping

# Code, links and what an app has written as a code of its own stay as they are.
_AS_IT_IS = re.compile(
    r"^ {0,3}(?P<fence>`{3,}|~{3,}).*?(?:^ {0,3}(?P=fence)[`~]*\s*?$|\Z)"
    r"|(?P<ticks>`+)(?!`).+?(?<!`)(?P=ticks)(?!`)"
    r"|\]\([^)\n]*\)|<[^<>\s][^<>\n]*>|\b[a-z][a-z0-9+.-]*://\S+",
    re.DOTALL | re.MULTILINE | re.IGNORECASE,
)


def replace_tokens(text: str, codes: Mapping[str, str], room: float = math.inf) -> str:
    """``text`` with every token of ``codes`` as its code, outside code and links.

    It grows by at most ``room`` characters; the tokens after that stay.
    """
    pattern = _pattern(codes)
    if pattern is None:
        return text

    def code(found: re.Match) -> str:
        nonlocal room
        token = found.group(0)
        if (more := len(codes[token]) - len(token)) > room:
            return token
        room -= more
        return codes[token]

    return change_words(text, lambda words: pattern.sub(code, words))


def change_words(text: str, change: Callable[[str], str]) -> str:
    """``text`` with every part that is neither code nor a link as ``change`` returns it."""
    parts, at = [], 0
    for kept in _AS_IT_IS.finditer(text):
        parts += [change(text[at : kept.start()]), kept.group(0)]
        at = kept.end()
    return "".join([*parts, change(text[at:])])


def tokens_in(text: str, tokens: Iterable[str]) -> list[str]:
    """Those of ``tokens`` that :func:`replace_tokens` finds, in order."""
    found: dict[str, None] = {}
    pattern = _pattern(tokens)
    if pattern is not None:
        for part in _AS_IT_IS.sub("\0", text).split("\0"):
            found |= dict.fromkeys(pattern.findall(part))
    return list(found)


def _pattern(tokens: Iterable[str]) -> re.Pattern | None:
    known = sorted(filter(None, tokens), key=len, reverse=True)
    if not known:
        return None
    # A time such as 10:30:00 holds no name.
    words = "|".join(map(re.escape, known))
    return re.compile(rf"(?<![A-Za-z0-9_])(?:{words})(?![A-Za-z0-9_])")


__all__ = ["change_words", "replace_tokens", "tokens_in"]
