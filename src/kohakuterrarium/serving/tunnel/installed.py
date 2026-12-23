"""Find a tunnel program the user installed."""

import os
import shutil
import time

_KEPT_SECONDS = 5
_answers: dict[tuple[str, str], tuple[float, str | None]] = {}


def installed_program(name: str) -> str | None:
    """A program on the PATH; never one in the current folder, as Windows would.

    An answer is kept for a few seconds: a page asks often, and the search is slow.
    """
    path = os.environ.get("PATH", "")
    asked, found = _answers.get((name, path), (0.0, None))
    fresh = asked and time.monotonic() - asked < _KEPT_SECONDS
    if not fresh or (found and not os.path.isfile(found)):
        found = _search(name, path)
        _answers[name, path] = (time.monotonic(), found)
    return found


def _search(name: str, path: str) -> str | None:
    found = (
        shutil.which(os.path.join(folder, name))
        for folder in path.split(os.pathsep)
        if os.path.isabs(folder)
    )
    return next((program for program in found if program), None)


__all__ = ["installed_program"]
