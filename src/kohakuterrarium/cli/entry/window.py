"""Whose window ``kt app`` opens: the installed desktop app's, or one that needs pywebview."""

import importlib.metadata
import importlib.util
import json
import shutil
import sys
import tomllib
from pathlib import Path

from kohakuterrarium.cli.open_in_app import shell_executable
from kohakuterrarium.cli.words import say
from kohakuterrarium.launcher.migration import is_launcher_install
from kohakuterrarium.launcher.package_install import package_install
from kohakuterrarium.launcher.paths import terminal_dir

_PACKAGE = "kohakuterrarium"
_EXTRA = "desktop"


def _pywebview() -> str:
    """pywebview in the version this KT asks for."""
    try:
        needs = importlib.metadata.requires(_PACKAGE) or []
    except importlib.metadata.PackageNotFoundError:
        needs = []
    for need in needs:
        what, _, when = need.partition(";")
        if what.startswith("pywebview") and _EXTRA in when:
            return what.strip()
    return "pywebview"


def _uv_tool(receipt: Path) -> str:
    """The ``uv tool`` command that keeps the extras; "" when it would lose anything else."""
    try:
        tool = tomllib.loads(receipt.read_text(encoding="utf-8"))["tool"]
        (own,) = tool["requirements"]
    except (OSError, ValueError, KeyError):
        return ""
    if set(own) - {"name", "extras"}:
        return ""
    extras = ",".join(sorted({*own.get("extras", ()), _EXTRA}))
    return f'uv tool install "{_PACKAGE}[{extras}]"'


def _pipx(metadata: Path) -> str:
    try:
        main = json.loads(metadata.read_text(encoding="utf-8"))["main_package"]
        name = f"{main['package']}{main.get('suffix') or ''}"
    except (OSError, ValueError, KeyError, TypeError):
        return ""
    return f'pipx inject {name} "{_pywebview()}"'


def _python() -> str:
    """This interpreter as a word of the shell."""
    if " " not in sys.executable:
        return sys.executable
    # PowerShell takes a quoted word for a text unless it is told to call it.
    call = "& " if sys.platform == "win32" else ""
    return f'{call}"{sys.executable}"'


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
    if is_launcher_install():
        if not _of_the_terminal():
            return ""
        return f'{_python()} -m pip install "{_pywebview()}"'
    prefix = Path(sys.prefix)
    if (receipt := prefix / "uv-receipt.toml").is_file() and (
        command := _uv_tool(receipt)
    ):
        return command
    if (metadata := prefix / "pipx_metadata.json").is_file() and (
        command := _pipx(metadata)
    ):
        return command
    if importlib.util.find_spec("pip") is None and shutil.which("uv"):
        return f'uv pip install --python "{sys.executable}" "{_pywebview()}"'
    return f'{_python()} -m pip install "{_pywebview()}"'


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
