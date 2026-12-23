"""The last line of the screen: the keys that work now, built from the key table."""

from rich.cells import cell_len

from kohakuterrarium.builtins.ktui.keys.state import KeyState
from kohakuterrarium.builtins.ktui.keys.table import KEYS
from kohakuterrarium.builtins.ktui.keys.words import word as translated

GAP = "   "


def key_line(state: KeyState, width: int, lang: str = "en") -> tuple[str, str]:
    """The line's left and right text for ``width`` cells in ``lang``: whole entries, as many as fit. The
    right end (at most half, as the footer draws it) starts with the way back."""
    left: list[str] = []
    right: list[str] = []
    for key in KEYS:
        here = key.hint is not None and key.page in ("", state.page)
        word = key.hint(state) if here else ""
        if word:
            (right if key.right else left).append(
                f"{key.show} {translated(word, lang)}"
            )
    end = _fit(right, width // 2)
    return _fit(left, width - (cell_len(end) + len(GAP) if end else 0)), end


def _fit(entries: list[str], room: int) -> str:
    line = ""
    for entry in entries:
        longer = f"{line}{GAP}{entry}" if line else entry
        if cell_len(longer) > room:
            break
        line = longer
    return line
