"""Which KTs the word ``kt`` can reach, when more than one is installed.

A shell runs the first ``kt`` on PATH, so the one-line install in the home folder hides the
one a package manager put into the system, or the other way round. ``kt --version``,
``kt doctor`` and ``kt self-update`` say so.
"""

import os
import re
from dataclasses import dataclass
from pathlib import Path

from kohakuterrarium.cli.words import say
from kohakuterrarium.launcher.package_install import PackageInstall, package_install

NAMES = ("kt.exe", "kt.cmd") if os.name == "nt" else ("kt",)
_PYTHON = re.compile(r'KT_PYTHON="?([^"\n]+)"')


@dataclass(frozen=True)
class KtCommand:
    """One ``kt`` on PATH, the interpreter it starts and the package it is part of."""

    path: Path
    python: Path | None
    package: PackageInstall | None

    def described(self) -> str:
        if self.package is not None:
            remove = self.package.remove_command()
            return f"{self.path}  ({self.package.manager}; {say('remove it with')}: {remove})"
        if self.python is not None:
            return f"{self.path}  ({say('remove it with')}: {self.path} self-uninstall)"
        return str(self.path)


def _command(path: Path) -> KtCommand:
    try:
        named = _PYTHON.search(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        named = None
    python = Path(named[1]) if named else None
    # a program beside its python/ folder, as winget unpacks it
    beside = path.resolve().parent / "python" / "python.exe"
    return KtCommand(path, python, package_install(python or beside))


def kt_commands() -> list[KtCommand]:
    """Every ``kt`` on PATH, in the order a shell looks, each one once."""
    found: dict[Path, KtCommand] = {}
    for folder in os.environ.get("PATH", "").split(os.pathsep):
        for name in NAMES if folder else ():
            path = Path(folder) / name
            if path.is_file():
                found.setdefault(path.resolve(), _command(path))
    return list(found.values())


def several_lines() -> list[str]:
    """What to tell the user when a package manager's KT is not the only one."""
    commands = kt_commands()
    if len(commands) < 2 or not any(one.package for one in commands):
        return []
    return [
        say("More than one KT is installed. A terminal runs the first of these:"),
        *(f"  {one.described()}" for one in commands),
    ]


def update_lines(package: PackageInstall) -> list[str]:
    """How the package manager updates KT, and how it learns of our source."""
    manager = package.manager
    lines = []
    if add_source := package.add_source_command():
        lines += [
            say(
                "{manager} does not know our source yet. Add it once; from then on KT is "
                "updated together with your system:",
                manager=manager,
            ),
            f"  {add_source}",
        ]
    return [
        *lines,
        say("KT was installed by {manager}, which also updates it:", manager=manager),
        f"  {package.update_command()}",
    ]


__all__ = ["KtCommand", "kt_commands", "several_lines", "update_lines"]
