"""The last line of an overlay: which key does what."""

from collections.abc import Iterable

from rich.text import Text

from kohakuterrarium.terminal.ktui.words import say


def key_hints(keys: Iterable[tuple[str, str]]) -> Text:
    """``enter save  esc cancel`` for pairs of a key and what it does."""
    hint = Text()
    for i, (key, does) in enumerate(keys):
        hint.append(f"{'  ' if i else ''}{say(key)}", style="cyan")
        hint.append(f" {say(does)}", style="dim")
    return hint


__all__ = ["key_hints"]
