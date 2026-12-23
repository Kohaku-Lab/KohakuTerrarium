"""The last line of the screen: the keys that work now, built from the key table."""

from rich.cells import cell_len

from kohakuterrarium.builtins.ktui.keys.state import KeyState
from kohakuterrarium.builtins.ktui.keys.table import KEYS
from kohakuterrarium.builtins.ktui.words import say

GAP = "   "


def key_line(state: KeyState, width: int) -> tuple[str, str]:
    """The line's left and right text for ``width`` cells: whole entries, as many as
    fit; those that stay (what enter and esc do) go last. The right end starts with the
    way back. It takes a third of the width, and up to half (as the footer draws it) for
    the way back alone or where the left end leaves room.
    """
    left: list[tuple[str, bool]] = []
    right: list[tuple[str, bool]] = []
    for key in KEYS:
        here = key.hint is not None and key.page in ("", state.page)
        word = key.hint(state) if here else ""
        if word:
            entry = (f"{key.show} {say(word)}", key.stays)
            (right if key.right else left).append(entry)
    way_back = [entry for entry in right if entry[1]]
    end = _fit(right, width // 3) or _fit(way_back, width // 2)
    start = _fit(left, width - (cell_len(end) + len(GAP) if end else 0))
    rest = width - (cell_len(start) + len(GAP) if start else 0)
    return start, _fit(right, min(rest, width // 2))


def _fit(entries: list[tuple[str, bool]], room: int) -> str:
    kept = list(entries)
    while cell_len(line := GAP.join(text for text, _ in kept)) > room:
        ends = [at for at, (_, stays) in enumerate(kept) if not stays]
        kept.pop(ends[-1] if ends else -1)
    return line
