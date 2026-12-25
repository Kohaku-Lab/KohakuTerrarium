"""A longer text over the conversation, with what can be done about it on keys."""

import shutil
from typing import TYPE_CHECKING

from kohakutui.ui import Component, Markdown, Scroll

from kohakuterrarium.terminal.ktui.words import say

if TYPE_CHECKING:
    from kohakuterrarium.terminal.ktui.shell.shell import KtuiShell

# the conversation above stays in sight by this much
LEFT = 8


def reading_rows() -> int:
    return max(6, shutil.get_terminal_size((100, 30)).lines - LEFT)


async def read(
    shell: "KtuiShell",
    title: str,
    body: str | list[Component],
    keys: dict[str, str] | None = None,
    most: int = 0,
) -> str:
    """Shows ``body`` until it is closed; the key of ``keys`` that was pressed, else "".
    ``most``: the rows it needs, when that is known."""
    parts = [Markdown(source=body)] if isinstance(body, str) else body
    words = {key: say(word) for key, word in (keys or {}).items()}
    rows = min(reading_rows(), most or 1000)
    if isinstance(body, str):
        rows = min(rows, body.count("\n") * 2 + 6)
    answer = await shell.panel(
        Scroll(title=title, height=rows, keys=words or None, top=True, children=parts)
    )
    return next((key for key, word in words.items() if word == answer), "")


__all__ = ["read"]
