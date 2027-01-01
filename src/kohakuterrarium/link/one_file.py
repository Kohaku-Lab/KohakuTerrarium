"""The program ``kt-link`` as one file, for a machine that has no KT."""

import re
from functools import cache
from pathlib import Path

_CLIENT = Path(__file__).with_name("client")
_ABOUT = """\
# kt-link: take part in a KohakuTerrarium session, or manage all, from outside.
# It needs only Python: python kt-link.py join CODE --at URL
import os
import sys

if __name__ == "__main__":
    # None of its modules lies beside it, where Python looks first.
    beside = os.path.dirname(os.path.abspath(__file__))
    sys.path[:] = [one for one in sys.path if os.path.abspath(one) != beside]
"""
_FROM_A_PART = re.compile(
    r"^from kohakuterrarium\.link\.client\.(\w+) import (?:\([^)]*\)|.*)\n",
    re.MULTILINE,
)


@cache
def one_file() -> str:
    """The parts of ``client/`` one after the other, put together once for this process;
    requires blocking."""
    parts: dict[str, str] = {}
    _add_part("__main__", parts)
    return "\n\n".join([_ABOUT, *parts.values()])


def _add_part(name: str, parts: dict[str, str]) -> None:
    """Add a part to ``parts``, after those whose names it uses."""
    if name in parts:
        return
    text = (_CLIENT / f"{name}.py").read_text(encoding="utf-8")
    for used in _FROM_A_PART.findall(text):
        _add_part(used, parts)
    parts[name] = _FROM_A_PART.sub("", text)


__all__ = ["one_file"]
