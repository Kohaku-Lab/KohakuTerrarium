"""What the terminal says of this install, and of others that ``kt`` can reach."""

import os
import platform
import sys
from itertools import takewhile
from pathlib import Path

import kohakuterrarium
from kohakuterrarium.cli.uninstall.own import is_own
from kohakuterrarium.cli.words import say
from kohakuterrarium.cli.words.layout import facts
from kohakuterrarium.hosting.installs.installs import (
    NAMES,
    KtCommand,
    kt_command,
    kt_commands,
)
from kohakuterrarium.hosting.installs.shims import build_plan, shim_path
from kohakuterrarium.hosting.installs.version import (
    detect_install_source,
    get_git_info,
    get_package_version,
)
from kohakuterrarium.launcher.migration import is_launcher_install
from kohakuterrarium.launcher.package_install import PackageInstall, package_version
from kohakuterrarium.launcher.trouble.managed import remove_there, update_there
from kohakuterrarium.utils.install.kind import NAME, as_typed, python_install

PACKAGE = Path(kohakuterrarium.__file__).resolve().parent


# Beside the folder of a command: in the home folder, of the system, of Windows.
_LIBRARIES = ("lib/python*/site-packages", "lib/python*/dist-packages", "site-packages")


def _version(one: KtCommand) -> str:
    """The version of a ``kt``, "" when no file tells it."""
    if one.package is not None:
        return package_version(one.package)
    if one.python is None or one.wrapped:
        return ""
    if version := python_install(one.python).version:
        return version
    for folder in _LIBRARIES:
        for found in one.path.parent.parent.glob(f"{folder}/{NAME}-*.dist-info"):
            return found.name.removeprefix(f"{NAME}-").removesuffix(".dist-info")
    return ""


def _removal(one: KtCommand) -> str:
    """The command that removes a ``kt``; empty when KT does not know it."""
    if one.is_gone:
        return f'{"del" if os.name == "nt" else "rm"} "{one.path}"'
    if one.package is not None:
        return one.package.remove_command()
    if one.python is None:
        return ""
    if one.wrapped:
        return f"{as_typed(one.path)} self-uninstall"
    return python_install(one.python).remove_command()


def _own_command() -> Path | None:
    """A ``kt`` that starts this KT, wherever it is."""
    beside = Path(sys.executable).parent
    places = [shim_path(build_plan(), "kt"), *(beside / name for name in NAMES)]
    return next((one for one in places if is_own(kt_command(one))), None)


def instead_lines(commands: list[KtCommand]) -> list[str]:
    """That the first of ``commands`` is not this KT, and what settles it; empty when it is."""
    before = list(takewhile(lambda one: not is_own(one), commands))
    if not before:
        return []
    first, own = before[0], _own_command()
    version = _version(first)
    which = f"{first.path} ({version})" if version else str(first.path)
    known = first.python is not None
    another = "The command kt starts another KohakuTerrarium: {which}"
    lines = [
        say(
            another if known else "The command kt starts another program: {which}",
            which=which,
        )
    ]
    if removals := list(dict.fromkeys(filter(None, map(_removal, before)))):
        settle = "To have kt start this one ({version}), remove that one:"
        lines.append(say(settle, version=get_package_version()))
        lines += [f"    {one}" for one in removals]
        if own is None and is_launcher_install():
            lines.append(say("Then run the installer once more."))
    if own is not None:
        lines.append(say("For now, start this one with its full path:"))
        lines.append(f"    {as_typed(own)}")
    return lines


def described(one: KtCommand) -> str:
    """Where a ``kt`` is and how to remove it."""
    if one.is_gone:
        gone = say("no longer starts: the Python it was made for is gone")
        return f"{one.path}  ({gone}: {one.python})"
    if one.python is None:
        return str(one.path)
    remove = _removal(one)
    if one.package is not None:
        how = f"{one.package.called}; " if one.package.called else ""
        if not remove:
            return f"{one.path}: {remove_there(one.package)}"
    elif one.wrapped:
        how = ""
    else:
        way = python_install(one.python).way
        how = f"{' '.join(filter(None, (_version(one), way)))}; "
    return f"{one.path}  ({how}{say('remove it with')}: {remove})"


def several_lines() -> list[str]:
    """What to tell the user when a terminal has more than one KT, or only another one."""
    commands = kt_commands()
    if len(commands) < 2:
        return instead_lines([one for one in commands if one.python])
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


__all__ = [
    "described",
    "format_version_report",
    "instead_lines",
    "several_lines",
    "update_lines",
]
