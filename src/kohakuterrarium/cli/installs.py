"""Which KTs the word ``kt`` can reach, when more than one is installed.

A shell runs the first ``kt`` on PATH, so the one-line install in the home folder hides the
one a package manager put into the system, or the other way round. ``kt --version``,
``kt doctor`` and ``kt self-update`` say so.
"""

import os
from dataclasses import dataclass
from pathlib import Path

from kohakuterrarium.cli.words import say
from kohakuterrarium.launcher.package_install import PackageInstall, package_install
from kohakuterrarium.utils.install.kind import as_typed, python_install, started_by

NAMES = ("kt.exe", "kt.cmd") if os.name == "nt" else ("kt",)


@dataclass(frozen=True)
class KtCommand:
    """One ``kt`` on PATH, the interpreter it starts and how it was installed.

    ``wrapped``: our own installer or a package manager made it, else a Python installer.
    """

    path: Path
    python: Path | None
    wrapped: bool
    package: PackageInstall | None

    @property
    def is_gone(self) -> bool:
        """Whether the interpreter it starts was moved or deleted."""
        return self.python is not None and not self.python.exists()

    def described(self) -> str:
        if self.is_gone:
            gone = say("no longer starts: the Python it was made for is gone")
            return f"{self.path}  ({gone}: {self.python})"
        if self.package is not None:
            how = f"{self.package.manager}; "
            remove = self.package.remove_command()
        elif self.python is None:
            return str(self.path)
        elif self.wrapped:
            how, remove = "", f"{as_typed(self.path)} self-uninstall"
        else:
            install = python_install(self.python)
            known = " ".join(filter(None, (install.version, install.way)))
            how, remove = f"{known}; ", install.remove_command()
        return f"{self.path}  ({how}{say('remove it with')}: {remove})"


def _command(path: Path) -> KtCommand:
    python, wrapped = started_by(path)
    # a program beside its python/ folder, as winget unpacks it
    beside = path.resolve().parent / "python" / "python.exe"
    package = package_install(python or beside)
    return KtCommand(path, python, wrapped, package)


def kt_commands() -> list[KtCommand]:
    """Every ``kt`` on PATH, in the order a shell looks, each one once."""
    found: dict[Path, KtCommand] = {}
    for folder in os.environ.get("PATH", "").split(os.pathsep):
        for name in NAMES if folder else ():
            path = Path(folder) / name
            if path.is_file():
                command = _command(path)
                found.setdefault(command.python or path.resolve(), command)
    return list(found.values())


def several_lines() -> list[str]:
    """What to tell the user when a terminal has more than one KT."""
    commands = kt_commands()
    if len(commands) < 2:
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
