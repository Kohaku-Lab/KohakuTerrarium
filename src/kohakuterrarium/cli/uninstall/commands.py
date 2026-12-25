"""The ``kt`` commands that KT made itself, and their folder on the user's PATH."""

import os
from pathlib import Path

from kohakuterrarium.cli.install.shell_path import remove_from_path
from kohakuterrarium.cli.uninstall.own import is_inside, own_folders
from kohakuterrarium.hosting.installs.shims import (
    SHIM_SUBCOMMANDS,
    build_plan,
    is_ours,
    shim_path,
)
from kohakuterrarium.utils.install.kind import PIPX, UV_TOOL, python_install, started_by
from kohakuterrarium.utils.platform.user_path import (
    is_on_user_path,
    remove_from_user_path,
)


def _made_by_us() -> list[Path]:
    plan = build_plan()
    paths = [shim_path(plan, name) for name in SHIM_SUBCOMMANDS]
    return [path for path in paths if os.path.lexists(path) and is_ours(path)]


def own_commands() -> list[Path]:
    """Those that start this KT, or one that is gone."""
    # uv and pipx link their commands into the same folder, and remove them themselves
    linked_by_tool = python_install().way in (UV_TOOL, PIPX)
    own, found = own_folders(), []
    for path in _made_by_us():
        python = started_by(path)[0]
        if python is None or not python.exists():
            found.append(path)
        elif is_inside(python, own) and not (linked_by_tool and path.is_symlink()):
            found.append(path)
    return found


def leave_path(going: list[Path]) -> list[str]:
    """Take the folder of the commands off PATH unless others than ``going`` stay in it;
    returns where it was."""
    if set(_made_by_us()) - set(going):
        return []
    folder = build_plan().target_dir
    left = []
    if is_on_user_path(folder):
        remove_from_user_path(folder)
        left.append(str(folder))
    if os.name != "nt":
        left += map(str, remove_from_path(Path.home()))
    return left


__all__ = ["leave_path", "own_commands"]
