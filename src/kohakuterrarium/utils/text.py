"""Text that every wire format and every file can carry, and words that mean yes."""

import re
from typing import Any

_HALF_CHARACTER = re.compile("[\ud800-\udfff]")
_YES = frozenset({"true", "yes", "on", "1"})


def clean_text(text: str) -> str:
    """``text`` as UTF-8 can hold it: pairs of half characters joined, others marked."""
    if text.isascii() or _HALF_CHARACTER.search(text) is None:
        return text
    return text.encode("utf-16-le", "surrogatepass").decode("utf-16-le", "replace")


def clean_values(value: Any) -> Any:
    """``value`` of plain JSON types with :func:`clean_text` on every text in it."""
    if isinstance(value, str):
        return clean_text(value)
    if isinstance(value, list):
        return [clean_values(item) for item in value]
    if isinstance(value, dict):
        return {clean_values(key): clean_values(item) for key, item in value.items()}
    return value


def says_yes(value: Any) -> bool:
    """Whether a yes-or-no argument of a model means yes, also when it is text."""
    return str(value).strip().lower() in _YES


def fault_text(fault: BaseException) -> str:
    """What an exception says, never empty."""
    if isinstance(fault, SystemExit):
        return f"The tool tried to end the whole program (exit code {fault.code})."
    return clean_text(str(fault)) or type(fault).__name__
