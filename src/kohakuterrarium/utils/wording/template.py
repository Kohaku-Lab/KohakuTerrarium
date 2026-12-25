"""Reading the values back out of a text that was filled into a template."""

import re
from collections.abc import Mapping
from functools import lru_cache


def values_of(template: str, text: str) -> dict[str, str] | None:
    """What stands for each ``{name}`` of ``template`` in ``text``, or None for another text."""
    found = _pattern(template).fullmatch(text)
    return found.groupdict() if found else None


def pattern_of(template: str, shapes: Mapping[str, str]) -> re.Pattern:
    """The pattern of a text filled into ``template``.

    ``shapes`` gives the pattern of a ``{name}`` that does not hold just any text.
    """
    seen: set[str] = set()

    def group(found: re.Match) -> str:
        name = found[1]
        if name in seen:
            return f"(?P={name})"
        seen.add(name)
        return f"(?P<{name}>{shapes.get(name, '.+?')})"

    named = re.sub(r"\\{(\w+)\\}", group, re.escape(template))
    return re.compile(named, re.DOTALL)


@lru_cache(maxsize=64)
def _pattern(template: str) -> re.Pattern:
    return pattern_of(template, {})


__all__ = ["pattern_of", "values_of"]
