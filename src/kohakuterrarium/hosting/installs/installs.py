"""Which KTs the word ``kt`` can reach, when more than one is installed.

A shell runs the first ``kt`` on PATH, so the one-line install in the home folder hides the
one a package manager put into the system, or the other way round.
"""

import os
from dataclasses import dataclass
from pathlib import Path

from kohakuterrarium.launcher.package_install import PackageInstall, package_install
from kohakuterrarium.utils.install.kind import started_by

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


def kt_command(path: Path) -> KtCommand:
    """The ``kt`` at ``path``."""
    python, wrapped = started_by(path)
    package = package_install(python) if python else None
    return KtCommand(path, python, wrapped, package)


def kt_commands(search: str | None = None) -> list[KtCommand]:
    """Every ``kt`` on PATH, or on the one given as ``search``, in the order a shell looks,
    each one once."""
    found: dict[Path, KtCommand] = {}
    search = os.environ.get("PATH", "") if search is None else search
    for folder in search.split(os.pathsep):
        for name in NAMES if folder else ():
            path = Path(folder) / name
            if os.path.isfile(path):
                command = kt_command(path)
                found.setdefault(command.python or path.resolve(), command)
    return list(found.values())


__all__ = ["NAMES", "KtCommand", "kt_command", "kt_commands"]
