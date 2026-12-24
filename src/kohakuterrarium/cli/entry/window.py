"""What ``kt app`` says when pywebview, which draws its window, is not installed."""

import importlib.util
import sys
from pathlib import Path

from kohakuterrarium.cli.words import say
from kohakuterrarium.launcher.migration import is_launcher_install
from kohakuterrarium.launcher.paths import terminal_dir
from kohakuterrarium.utils.install.kind import add_command


def _install_command() -> str:
    """What adds pywebview to this KT; "" when it belongs to the desktop app."""
    one_line = terminal_dir().resolve() in Path(sys.executable).resolve().parents
    if is_launcher_install() and not one_line:
        return ""
    return add_command("pywebview", "desktop")


def window_missing() -> str | None:
    """Why ``kt app`` cannot open a window and what to do, or None when it can."""
    if importlib.util.find_spec("webview") is not None:
        return None
    if command := _install_command():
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
