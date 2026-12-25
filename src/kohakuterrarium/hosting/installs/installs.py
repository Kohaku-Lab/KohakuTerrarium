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


__all__ = ["KtCommand", "kt_commands"]
