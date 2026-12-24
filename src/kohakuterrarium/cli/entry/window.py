"""What ``kt app`` says when pywebview, which draws its window, is not installed."""

import importlib.util

from kohakuterrarium.cli.entry.extras import command_to_add
from kohakuterrarium.cli.words import say


def window_missing() -> str | None:
    """Why ``kt app`` cannot open a window and what to do, or None when it can."""
    if importlib.util.find_spec("webview") is not None:
        return None
    if command := command_to_add("desktop", "pywebview"):
        return say(
            "`kt app` needs pywebview for its window. Install it with `{command}`, "
            "or use `kt web` in the browser.",
            command=command,
        )
    return say(
        "This KT belongs to the desktop app: open KohakuTerrarium itself for a "
        "window, or use `kt web` in the browser."
    )


__all__ = ["window_missing"]
