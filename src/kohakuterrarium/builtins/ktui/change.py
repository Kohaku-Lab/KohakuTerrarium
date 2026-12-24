"""A change of a file as lines of text: what goes, what comes and what stays, long lines
wrapped and nothing left out unnoticed. For the user who approves it or reads it afterwards.
"""

from collections.abc import Iterable
from difflib import SequenceMatcher
from itertools import groupby
from typing import Any

from kohakutui.ui import Stack, Text

from kohakuterrarium.builtins.plugins.permgate.arguments import describe_args

GOES, COMES, SAID = "danger", "ok", "muted"
LEFT_OUT = "⋯"
# above this many pairs of lines the old text goes whole and the new one comes whole
MAX_PAIRS = 4_000_000

# a line and its tone
Line = tuple[str, str | None]


def change_lines(
    tool: str, args: list[dict[str, Any]], context: int | None = None
) -> list[Line] | None:
    """The change a call of ``tool`` makes, its other arguments first; None when the call is
    no change of a file or its arguments were cut.

    ``args`` as ``shown_args`` gives them; ``context``: the unchanged lines kept around each
    change, None for all.
    """
    if any("size" in arg for arg in args):
        return None
    named = {arg["name"]: arg for arg in args}
    if "old" in named and "new" in named:
        change = compared(named["old"]["value"], named["new"]["value"], context)
        used = {"old", "new"}
    elif tool == "multi_edit" and named.get("edits", {}).get("items"):
        change, used = [], {"edits"}
        items = named["edits"]["items"]
        for number, item in enumerate(items, 1):
            lines = change_lines("edit", item, context)
            if lines is None:
                return None
            if len(items) > 1:
                change.append((f"{number}/{len(items)}", SAID))
            change += lines
    elif tool == "edit" and "diff" in named:
        change, used = [_patched(t) for t in _split(named["diff"]["value"])], {"diff"}
    elif tool == "write" and "content" in named:
        change = [(f"+ {text}", COMES) for text in _split(named["content"]["value"])]
        used = {"content"} if change else set()
    else:
        return None
    others = describe_args([arg for arg in args if arg["name"] not in used])
    return [(text, None) for text in _split(others)] + change


def counts(lines: Iterable[Line]) -> tuple[int, int]:
    """How many lines come and how many go."""
    tones = [tone for _, tone in lines]
    return tones.count(COMES), tones.count(GOES)


def drawn(lines: Iterable[Line]) -> Stack:
    """``lines`` to draw, neighbours of one tone together."""
    parts = groupby(lines, key=lambda line: line[1])
    return Stack(
        children=[
            Text("\n".join(text for text, _ in part), tone=tone, code=True)
            for tone, part in parts
        ]
    )


def _split(text: str) -> list[str]:
    return text.split("\n") if text else []


def _patched(text: str) -> Line:
    """A line of a unified diff."""
    if text.startswith(("@@", "---", "+++")):
        return text, SAID
    return text, {"-": GOES, "+": COMES}.get(text[:1])


def compared(old: str, new: str, context: int | None = None) -> list[Line]:
    """What takes ``old`` to ``new`` (``context`` as for :func:`change_lines`)."""
    before, after = _split(old), _split(new)
    if len(before) * len(after) > MAX_PAIRS:
        steps = [("replace", 0, len(before), 0, len(after))]
    else:
        steps = SequenceMatcher(None, before, after).get_opcodes()
    lines: list[Line] = []
    for at, (step, a, b, c, d) in enumerate(steps):
        if step != "equal":
            lines += [(f"- {text}", GOES) for text in before[a:b]]
            lines += [(f"+ {text}", COMES) for text in after[c:d]]
            continue
        same: list[Line] = [(f"  {text}", None) for text in before[a:b]]
        head = context if at else 0
        tail = context if at < len(steps) - 1 else 0
        if context is not None and len(same) > head + tail:
            same = [*same[:head], (LEFT_OUT, SAID), *same[len(same) - tail :]]
        lines += same
    return lines


__all__ = ["Line", "change_lines", "compared", "counts", "drawn"]
