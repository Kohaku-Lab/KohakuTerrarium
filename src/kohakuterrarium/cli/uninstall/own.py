"""What on this computer belongs to the KT that runs, and what to another one."""

import os
import sys
from pathlib import Path

from kohakuterrarium.cli.open_in_app import shell_executable
from kohakuterrarium.hosting.installs.installs import KtCommand, kt_commands
from kohakuterrarium.launcher.migration import is_launcher_install
from kohakuterrarium.launcher.package_install import package_install
from kohakuterrarium.launcher.paths import (
    lock_path,
    package_releases_dir,
    runtime_dir,
    terminal_dir,
)
from kohakuterrarium.utils.process.interpreter import python_command

# In the runtime folder, but of KT itself: the sessions that ran and the key of its server.
_NOT_OF_THE_LAUNCHER = ("live.kvault", "host-api")


def _real(path: Path) -> Path:
    return Path(os.path.normcase(os.path.realpath(path)))


def is_inside(path: Path, folders: list[Path]) -> bool:
    """Whether ``path``, itself perhaps a link to elsewhere, lies in one of ``folders``."""
    place = _real(path.parent) / os.path.normcase(path.name)
    return any(_real(folder) in (place, *place.parents) for folder in folders)


def own_folders() -> list[Path]:
    """The folders that the programs of this KT start from."""
    if package := package_install():
        return [package.root, package_releases_dir()]
    if is_launcher_install() and not is_desktop_app():
        return [runtime_dir()]
    return [Path(sys.executable).parent, Path(python_command()[0]).parent]


def is_own(command: KtCommand) -> bool:
    """Whether ``command`` starts this KT."""
    return command.python is not None and is_inside(command.python, own_folders())


def other_commands() -> list[KtCommand]:
    """Every ``kt`` on PATH that starts another KT than this one."""
    own = own_folders()
    return [
        command
        for command in kt_commands()
        if command.python and not command.is_gone
        if not is_inside(command.python, own)
    ]


def is_shared() -> bool:
    """Whether another KT here uses the same folder."""
    beside_the_app = is_desktop_app() and terminal_dir().exists()
    return beside_the_app or _app_is_beside() or bool(other_commands())


def _app_is_beside() -> bool:
    """Whether this KT is the terminal install and the desktop app is here too."""
    of_the_terminal = is_launcher_install() and not is_desktop_app()
    return of_the_terminal and shell_executable() is not None


def is_desktop_app() -> bool:
    """Whether this KT runs on the Python of the desktop app."""
    return is_launcher_install() and not is_inside(
        Path(python_command()[0]), [terminal_dir()]
    )


def runtime_parts() -> list[Path]:
    """What the launcher or a package put into the runtime folder, for this KT."""
    folder = runtime_dir()
    if package_install():
        if not package_releases_dir().exists():
            return []
        # the updates of another install take the lock too
        lock = [] if other_commands() else [lock_path()]
        return [package_releases_dir(), *lock]
    if is_desktop_app() and terminal_dir().exists():
        return []  # the terminal install runs the same releases
    if _app_is_beside():
        return [path for path in [terminal_dir()] if path.exists()]
    if not is_launcher_install():
        # the rest of a one-line install whose commands are gone
        in_use = any(one.wrapped and not one.package for one in other_commands())
        if in_use or not terminal_dir().exists():
            return []
    parts = sorted(folder.iterdir()) if folder.is_dir() else []
    return [path for path in parts if not path.name.startswith(_NOT_OF_THE_LAUNCHER)]


__all__ = [
    "is_desktop_app",
    "is_inside",
    "is_own",
    "is_shared",
    "other_commands",
    "own_folders",
    "runtime_parts",
]
