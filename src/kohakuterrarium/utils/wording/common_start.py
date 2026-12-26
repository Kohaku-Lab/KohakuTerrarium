"""What several texts have in common at their begin."""

from collections.abc import Sequence


def common_start(texts: Sequence[str]) -> str:
    """The longest text that all of ``texts`` begin with, letter by letter."""
    if not texts:
        return ""
    # What the first and the last of them in order share, all between them share too.
    first, last = min(texts), max(texts)
    same = 0
    while same < len(first) and first[same] == last[same]:
        same += 1
    return first[:same]


__all__ = ["common_start"]
