"""What the terminal says of this install, and of others that ``kt`` can reach."""

import os
import platform
import sys
from pathlib import Path

import kohakuterrarium
from kohakuterrarium.cli.installs import KtCommand, kt_commands
from kohakuterrarium.cli.version import (
    detect_install_source,
    get_git_info,
    get_package_version,
)
from kohakuterrarium.cli.words import say
from kohakuterrarium.launcher.package_install import PackageInstall
from kohakuterrarium.utils.install.kind import as_typed, python_install

PACKAGE = Path(kohakuterrarium.__file__).resolve().parent


def described(one: KtCommand) -> str:
    """Where a ``kt`` is and how to remove it."""
    if one.is_gone:
        gone = say("no longer starts: the Python it was made for is gone")
        return f"{one.path}  ({gone}: {one.python})"
    if one.package is not None:
        how = f"{one.package.manager}; "
        remove = one.package.remove_command()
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


def format_version_report(verbose: bool = False) -> str:
    """Format package, runtime, and optional environment identity details."""
    package_path = PACKAGE
    git = get_git_info()
    lines = [
        "KohakuTerrarium",
        f"  version:      {get_package_version()}",
        f"  install:      {detect_install_source()}",
        f"  package path: {package_path}",
        f"  python:       {platform.python_version()}",
        f"  executable:   {sys.executable}",
        f"  git commit:   {git['summary']}",
    ]

    if git.get("available") and git.get("branch"):
        lines.append(f"  git branch:   {git['branch']}")

    if verbose:
        lines.extend(
            [
                f"  full commit:  {git['commit'] or 'n/a'}",
                f"  platform:     {platform.platform()}",
                f"  system:       {platform.system()} {platform.release()} ({platform.machine()})",
                f"  processor:    {platform.processor() or 'unknown'}",
                f"  cwd:          {Path.cwd()}",
            ]
        )
        virtual_env = os.environ.get("VIRTUAL_ENV")
        if virtual_env:
            lines.append(f"  venv:         {virtual_env}")

    if others := several_lines():
        lines += ["", *others]

    return "\n".join(lines)


__all__ = ["described", "format_version_report", "several_lines", "update_lines"]
