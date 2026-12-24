"""Whose window ``kt app`` opens: the installed desktop app's, or one that needs pywebview."""

import importlib.util
import sys
from pathlib import Path

from kohakuterrarium.cli.open_in_app import shell_executable
from kohakuterrarium.cli.words import say
from kohakuterrarium.launcher.migration import is_launcher_install
from kohakuterrarium.launcher.package_install import package_install
from kohakuterrarium.launcher.paths import terminal_dir
from kohakuterrarium.utils.install.kind import add_command


def _of_the_terminal() -> bool:
    """Whether the one-line install brought this Python."""
    return terminal_dir().resolve() in Path(sys.executable).resolve().parents


def installed_app() -> Path | None:
    """The desktop app this KT came with, once it has been started."""
    if not (is_launcher_install() or package_install()) or _of_the_terminal():
        return None
    return shell_executable()


def _install_command() -> str:
    """What adds pywebview to this KT; "" when it belongs to the desktop app."""
    if is_launcher_install() and not _of_the_terminal():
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


__all__ = ["installed_app", "window_missing"]
