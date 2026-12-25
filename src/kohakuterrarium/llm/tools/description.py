"""What a model that has only some of the tools is told about each of them."""

import re
from collections.abc import Container, Iterable

_NOT_FOR = re.compile(r"\s*Not for [^.]*? - (?:use|dispatch) (?P<names>[^.]+)\.\s*$")
_NAME = re.compile(r"[a-z][a-z0-9_]*")
_ALIKE = re.compile(r",\s*|\s+or\s+")


def fitting(description: str, there: Container[str]) -> str:
    """``description`` without the advice to use tools that are not ``there``."""
    clause = _NOT_FOR.search(description)
    if clause is None:
        return description
    named = [one.strip() for one in _ALIKE.split(clause["names"])]
    if not all(_NAME.fullmatch(name) for name in named):
        return description
    left = [name for name in named if name in there]
    if left == named:
        return description
    if not left:
        return description[: clause.start()]
    start, end = clause.span("names")
    return f"{description[:start]}{', '.join(left)}{description[end:]}"


def names_in(*lists: Iterable[str]) -> frozenset[str]:
    """Every name of ``lists``, to look descriptions up in."""
    return frozenset(name for names in lists for name in names)
