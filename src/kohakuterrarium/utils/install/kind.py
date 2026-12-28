"""How a KT got onto the computer, and the commands that repair, extend or remove it."""

import importlib.metadata
import importlib.util
import json
import os
import re
import shutil
import sys
import sysconfig
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.request import url2pathname

from kohakuterrarium import __version__
from kohakuterrarium.launcher.migration import is_launcher_install
from kohakuterrarium.launcher.package_install import package_install

try:
    from kohakuterrarium.utils.file.text.toml import tomllib
except ImportError:  # Python 3.10, and it can be what is missing
    tomllib = None

NAME = "kohakuterrarium"

UV_TOOL = "uv tool"
PIPX = "pipx"
UV = "uv"
PIP = "pip"

_GUARD = "EXTERNALLY-MANAGED"
_WRAPPED = re.compile(r'KT_PYTHON="?([^"\n]+)"')
# In the first line of a script; in the one after it, quoted, when the path has a space.
_SCRIPT = re.compile(r"""^#!(/[^\s"']*python[\d.]*)|exec' ["'](/[^"'\n]+)["']""", re.M)
# In the programs that pip and uv make on Windows.
_PROGRAM = re.compile(rb"([A-Za-z]:\\[^\x00\"\r\n<>|]*?python\.exe)", re.IGNORECASE)


def as_typed(program: str | Path) -> str:
    """A program as a word of the shell."""
    if " " not in str(program):
        return str(program)
    # PowerShell takes a quoted word for a text unless it is told to call it.
    call = "& " if sys.platform == "win32" else ""
    return f'{call}"{program}"'


def started_by(command: Path) -> tuple[Path | None, bool]:
    """The interpreter that the program ``command`` starts, when it can be told, and
    whether our own installer or a package manager made that program."""
    try:
        content = command.read_bytes()
    except OSError:
        return None, False
    if content[:2] == b"MZ":
        named = _PROGRAM.findall(content)
        return (Path(os.fsdecode(named[-1])) if named else None), False
    text = content.decode("utf-8", errors="replace")
    if wrapped := _WRAPPED.search(text):
        return Path(wrapped[1]), True
    script = _SCRIPT.search(text)
    return (Path(script[1] or script[2]) if script else None), False


@dataclass(frozen=True)
class PythonInstall:
    """A KT that a Python installer put into the environment of ``python``."""

    python: Path
    way: str
    name: str = NAME

    def pip(self, verb: str) -> str:
        """``pip install`` or ``pip uninstall`` for this environment."""
        if self.way == UV:
            return f'uv pip {verb} --python "{self.python}"'
        command = f"{as_typed(self.python)} -m pip {verb}"
        return f"{command} --break-system-packages" if self._is_guarded() else command

    def remove_command(self) -> str:
        if self.way in (UV_TOOL, PIPX):
            return f"{self.way} uninstall {self.name}"
        return f"{self.pip('uninstall')} {NAME}"

    @property
    def version(self) -> str:
        """The version in that environment, "" when it cannot be told."""
        folders = ("lib/python*/site-packages", "Lib/site-packages")
        for folder in folders:
            for found in _root(self.python).glob(f"{folder}/{NAME}-*.dist-info"):
                return found.name.removeprefix(f"{NAME}-").removesuffix(".dist-info")
        return ""

    def _is_guarded(self) -> bool:
        """Whether pip refuses to touch this Python, a part of the system, unasked."""
        if _is_running(self.python):
            stdlib = Path(sysconfig.get_path("stdlib"))
            own = sys.prefix != sys.base_prefix
            return not own and (stdlib / _GUARD).is_file()
        if (_root(self.python) / "pyvenv.cfg").is_file():
            return False
        # Homebrew links to its Python from elsewhere.
        roots = {_root(self.python), _root(self.python.resolve())}
        return any(True for one in roots for _ in one.glob(f"lib/python*/{_GUARD}"))


def _is_running(python: Path) -> bool:
    return python == Path(sys.executable)


def _root(python: Path) -> Path:
    if _is_running(python):
        return Path(sys.prefix)
    in_scripts = python.parent.name.lower() in ("bin", "scripts")
    return python.parent.parent if in_scripts else python.parent


def _has_pip(python: Path, root: Path) -> bool:
    if _is_running(python):
        return importlib.util.find_spec("pip") is not None
    if not (root / "pyvenv.cfg").is_file():
        return True
    folders = ("lib/python*/site-packages/pip", "Lib/site-packages/pip")
    return any(True for folder in folders for _ in root.glob(folder))


def python_install(python: str | Path | None = None) -> PythonInstall:
    """The KT in the environment of ``python`` (default: this interpreter)."""
    python = Path(python or sys.executable)
    root = _root(python)
    if (root / "uv-receipt.toml").is_file():
        return PythonInstall(python, UV_TOOL)
    if (metadata := root / "pipx_metadata.json").is_file():
        return PythonInstall(python, PIPX, _pipx_name(metadata))
    by_uv = shutil.which("uv") and not _has_pip(python, root)
    return PythonInstall(python, UV if by_uv else PIP)


def _pipx_name(metadata: Path) -> str:
    try:
        main = json.loads(metadata.read_text(encoding="utf-8"))["main_package"]
        return f"{main['package']}{main.get('suffix') or ''}"
    except (OSError, ValueError, KeyError, TypeError):
        return NAME


def _source() -> tuple[dict[str, Any], str]:
    """What the installer wrote down of where this KT is from, and its version."""
    try:
        known = importlib.metadata.distribution(NAME)
        source = json.loads(known.read_text("direct_url.json") or "{}")
        return source, known.metadata["Version"] or __version__
    except (importlib.metadata.PackageNotFoundError, OSError, ValueError, KeyError):
        return {}, __version__


def checkout_folder() -> Path | None:
    """The folder with the source of this KT, when it runs from there."""
    source, _ = _source()
    if source.get("dir_info", {}).get("editable"):
        return Path(url2pathname(source["url"].removeprefix("file://")))
    return None


def _came_from() -> str:
    """What pip installs to get this very KT again."""
    if folder := checkout_folder():
        return f'-e "{folder}"'
    source, version = _source()
    url = source.get("url")
    if not url:
        return f"{NAME}=={version}"
    if vcs := source.get("vcs_info"):
        url = f"{vcs['vcs']}+{url}@{vcs['commit_id']}"
    return f'"{NAME} @ {url}"'


def repair_command(damaged: Sequence[str] = (), complete: bool = False) -> str:
    """The one command that makes this KT whole; "" where only its installer can, or a
    package manager whose command KT does not know.

    ``damaged`` are the packages whose files are to be laid again, with their versions;
    ``complete``: nothing else is wrong.
    """
    if package := package_install():
        return package.repair_command()
    if is_launcher_install():
        return "kt --reset-runtime" if shutil.which("kt") else ""
    install = python_install()
    if install.way == UV_TOOL:
        return f"uv tool upgrade --reinstall {NAME}"
    if install.way == PIPX:
        return f"pipx reinstall {install.name}"
    again = "--reinstall" if install.way == UV else "--force-reinstall"
    if not damaged:
        return f"{install.pip('install')} {_came_from()}"
    if not complete:
        return f"{install.pip('install')} {again} {_came_from()}"
    what = " ".join(
        _came_from() if one.startswith(f"{NAME}==") else one for one in damaged
    )
    return f"{install.pip('install')} {again} --no-deps {what}"


def clear_command(names: Sequence[str]) -> str:
    """What removes the libraries ``names`` from the environment of this KT."""
    install = python_install()
    if install.way in (UV_TOOL, PIPX):
        # The environment is KT's alone, and made anew has only what it needs.
        return repair_command()
    return f"{install.pip('uninstall')} {' '.join(names)}"


def _uv_tool_with(receipt: Path, extra: str) -> str:
    """The ``uv tool`` command that keeps the extras; "" when it would lose anything else."""
    if tomllib is None:
        return ""
    try:
        tool = tomllib.loads(receipt.read_text(encoding="utf-8"))["tool"]
        (own,) = tool["requirements"]
    except (OSError, ValueError, KeyError):
        return ""
    if set(own) - {"name", "extras"}:
        return ""
    extras = ",".join(sorted({*own.get("extras", ()), extra}))
    return f'uv tool install "{NAME}[{extras}]"'


def _asked_for(package: str, extra: str) -> str:
    """``package`` in the version that the extra ``extra`` of this KT asks for."""
    try:
        needs = importlib.metadata.requires(NAME) or []
    except importlib.metadata.PackageNotFoundError:
        needs = []
    for need in needs:
        what, _, when = need.partition(";")
        if what.startswith(package) and extra in when:
            return what.strip()
    return package


def add_command(package: str, extra: str) -> str:
    """What adds ``package``, which the extra ``extra`` brings, to this KT."""
    install = python_install()
    asked = _asked_for(package, extra)
    root = Path(sys.prefix)
    if install.way == UV_TOOL and (
        own := _uv_tool_with(root / "uv-receipt.toml", extra)
    ):
        return own
    if install.way == PIPX:
        return f'pipx inject {install.name} "{asked}"'
    if install.way == UV_TOOL and not _has_pip(install.python, root):
        install = PythonInstall(install.python, UV)
    elif install.way == UV_TOOL:
        install = PythonInstall(install.python, PIP)
    return f'{install.pip("install")} "{asked}"'


__all__ = [
    "NAME",
    "PythonInstall",
    "add_command",
    "as_typed",
    "checkout_folder",
    "clear_command",
    "python_install",
    "repair_command",
    "started_by",
]
