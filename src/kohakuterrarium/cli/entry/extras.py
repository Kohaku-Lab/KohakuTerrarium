"""The command that adds a library KT can do without, for each way KT is installed."""

import importlib.metadata
import importlib.util
import json
import shutil
import sys
import tomllib
from pathlib import Path

from kohakuterrarium.cli.words import say
from kohakuterrarium.launcher.migration import is_launcher_install
from kohakuterrarium.launcher.paths import terminal_dir

_PACKAGE = "kohakuterrarium"


def _asked_for(extra: str, package: str) -> str:
    """``package`` of ``extra`` in the version this KT asks for."""
    try:
        needs = importlib.metadata.requires(_PACKAGE) or []
    except importlib.metadata.PackageNotFoundError:
        needs = []
    for need in needs:
        what, _, when = need.partition(";")
        if what.startswith(package) and extra in when:
            return what.strip()
    return package


def _uv_tool(receipt: Path, extra: str) -> str:
    """The ``uv tool`` command that keeps the extras; "" when it would lose anything else."""
    try:
        tool = tomllib.loads(receipt.read_text(encoding="utf-8"))["tool"]
        (own,) = tool["requirements"]
    except (OSError, ValueError, KeyError):
        return ""
    if set(own) - {"name", "extras"}:
        return ""
    extras = ",".join(sorted({*own.get("extras", ()), extra}))
    return f'uv tool install "{_PACKAGE}[{extras}]"'


def _pipx(metadata: Path, needed: str) -> str:
    try:
        main = json.loads(metadata.read_text(encoding="utf-8"))["main_package"]
        name = f"{main['package']}{main.get('suffix') or ''}"
    except (OSError, ValueError, KeyError, TypeError):
        return ""
    return f'pipx inject {name} "{needed}"'


def _python() -> str:
    """This interpreter as a word of the shell."""
    if " " not in sys.executable:
        return sys.executable
    # PowerShell takes a quoted word for a text unless it is told to call it.
    call = "& " if sys.platform == "win32" else ""
    return f'{call}"{sys.executable}"'


def command_to_add(extra: str, package: str) -> str:
    """What adds ``package``, the one of ``extra``, to this KT; "" when it belongs to the
    desktop app."""
    needed = _asked_for(extra, package)
    if is_launcher_install():
        if terminal_dir().resolve() not in Path(sys.executable).resolve().parents:
            return ""
        return f'{_python()} -m pip install "{needed}"'
    prefix = Path(sys.prefix)
    if (receipt := prefix / "uv-receipt.toml").is_file() and (
        command := _uv_tool(receipt, extra)
    ):
        return command
    if (metadata := prefix / "pipx_metadata.json").is_file() and (
        command := _pipx(metadata, needed)
    ):
        return command
    if importlib.util.find_spec("pip") is None and shutil.which("uv"):
        return f'uv pip install --python "{sys.executable}" "{needed}"'
    return f'{_python()} -m pip install "{needed}"'


def tell_of_ktui() -> None:
    """Say how to add ktui, where a former terminal interface opens in its place."""
    if command := command_to_add("ktui", "kohakutui"):
        missing = "ktui, the terminal interface of KT, is not installed here. Add it: {command}"
        print(say(missing, command=command))


__all__ = ["command_to_add", "tell_of_ktui"]
