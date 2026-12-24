"""Reading the values back out of a text that was filled into a template."""

import re
from functools import lru_cache


def values_of(template: str, text: str) -> dict[str, str] | None:
    """What stands for each ``{name}`` of ``template`` in ``text``, or None for another text."""
    found = _pattern(template).fullmatch(text)
    return found.groupdict() if found else None


@lru_cache(maxsize=64)
def _pattern(template: str) -> re.Pattern:
    seen: set[str] = set()

    def group(found: re.Match) -> str:
        name = found[1]
        if name in seen:
            return f"(?P={name})"
        seen.add(name)
        return f"(?P<{name}>.+?)"

    named = re.sub(r"\\{(\w+)\\}", group, re.escape(template))
    return re.compile(named, re.DOTALL)


__all__ = ["values_of"]
