"""What the terminal says of this install, and of others that ``kt`` can reach."""

import os
import platform
import sys
from pathlib import Path

import kohakuterrarium
from kohakuterrarium.cli.words import say
from kohakuterrarium.cli.words.layout import facts
from kohakuterrarium.hosting.installs.installs import KtCommand, kt_commands
from kohakuterrarium.hosting.installs.version import (
    detect_install_source,
    get_git_info,
    get_package_version,
)
from kohakuterrarium.launcher.package_install import PackageInstall
from kohakuterrarium.launcher.trouble.managed import remove_there, update_there
from kohakuterrarium.utils.install.kind import as_typed, python_install

PACKAGE = Path(kohakuterrarium.__file__).resolve().parent


def described(one: KtCommand) -> str:
    """Where a ``kt`` is and how to remove it."""
    if one.is_gone:
        gone = say("no longer starts: the Python it was made for is gone")
        return f"{one.path}  ({gone}: {one.python})"
    if one.package is not None:
        how = f"{one.package.called}; " if one.package.called else ""
        remove = one.package.remove_command()
        if not remove:
            return f"{one.path}: {remove_there(one.package)}"
    elif one.python is None:
        return str(one.path)
    elif one.wrapped:
        how, remove = "", f"{as_typed(one.path)} self-uninstall"
    else:
        install = python_install(one.python)
        known = " ".join(filter(None, (install.version, install.way)))
        how, remove = f"{known}; ", install.remove_command()
    return f"{one.path}  ({how}{say('remove it with')}: {remove})"


def several_lines() -> list[str]:
    """What to tell the user when a terminal has more than one KT."""
    commands = kt_commands()
    if len(commands) < 2:
        return []
    return [
        say("More than one KT is installed. A terminal runs the first of these:"),
        *(f"  {described(one)}" for one in commands),
    ]


def update_lines(package: PackageInstall) -> list[str]:
    """How the package manager updates KT, and how it learns of our source."""
    manager = package.called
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
    command = package.update_command()
    if not (command and package.called):
        return [*lines, update_there(package), *([f"  {command}"] if command else [])]
    return [
        *lines,
        say("KT was installed by {manager}, which also updates it:", manager=manager),
        f"  {command}",
    ]


def format_version_report(verbose: bool = False) -> str:
    """Format package, runtime, and optional environment identity details."""
    package_path = PACKAGE
    git = get_git_info()
    commit = git["commit"] if verbose else git["short_commit"]
    if commit and git["dirty"]:
        commit = say("{commit} (changed)", commit=commit)
    rows = [
        ("version", get_package_version()),
        ("install", detect_install_source()),
        ("in the folder", package_path),
        ("python", platform.python_version()),
        ("program", sys.executable),
        ("commit", commit),
        ("branch", git["branch"]),
    ]
    if verbose:
        rows += [
            ("system", f"{platform.platform()} ({platform.machine()})"),
            ("processor", platform.processor() or say("not known")),
            ("this folder", Path.cwd()),
            ("venv", os.environ.get("VIRTUAL_ENV")),
        ]
    lines = ["KohakuTerrarium", *facts((say(name), value) for name, value in rows)]

    if others := several_lines():
        lines += ["", *others]

    return "\n".join(lines)


__all__ = ["described", "format_version_report", "several_lines", "update_lines"]
