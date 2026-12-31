"""How long a search through folders may take, and what it says of folders left out."""

import math
import os
import time
from collections.abc import Iterable
from pathlib import Path

from kohakuterrarium.utils.file.listing import shown_path
from kohakuterrarium.utils.file.walk import Watch

_NAMED = 5


def watch_for(seconds: float) -> Watch:
    """A watch that ends a search after ``seconds``; 0 for no limit."""
    return Watch(until=time.monotonic() + seconds if seconds else math.inf)


def left_out(
    watch: Watch, seconds: float, folder: str | Path | None, *, found: bool
) -> str:
    """The lines about what a search did not look at, each in brackets; mostly empty.

    ``folder`` is the working folder. Links are only told of when nothing was ``found``.
    """
    lines = []
    if watch.cut:
        rest = _named(shown_path(path, folder) for path in watch.unfinished())
        lines.append(
            f"(Cut after {seconds:g} s"
            + (f", not searched to the end: {rest}" if rest else "")
            + ". A narrower path, or a larger timeout, finds the rest.)"
        )
    if watch.system:
        lines.append(
            f"(Not searched: {', '.join(watch.system)}, where the system shows its "
            "processes and devices as files.)"
        )
    if watch.linked and not found:
        links = _named(
            f"{shown_path(link, folder)} is {shown_path(os.path.realpath(link), folder)}"
            for link in watch.linked
        )
        lines.append(f"(Linked folders were searched where they lead: {links}.)")
    return "\n".join(lines)


def _named(names: Iterable[str]) -> str:
    names = list(names)
    more = len(names) - _NAMED
    return ", ".join(names[:_NAMED]) + (f" and {more} more" if more > 0 else "")


__all__ = ["left_out", "watch_for"]
