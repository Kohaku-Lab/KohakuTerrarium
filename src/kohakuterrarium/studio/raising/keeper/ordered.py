"""What runs without a question while a creature is raised.

The user ordered the creature: what stays in its folder, and in the folder Studio made
for its trial, was asked for. What the keeper changes there is marked and taken back
with one press.
"""

from collections.abc import Callable
from pathlib import Path
from typing import Any

from kohakuterrarium.builtins.plugins.permgate.ordered import Judge
from kohakuterrarium.builtins.tools.bash.bash import ShellTool
from kohakuterrarium.builtins.tools.python import PythonTool
from kohakuterrarium.modules.tool.base import resolve_tool_path
from kohakuterrarium.modules.tool.folder import command_place
from kohakuterrarium.studio.raising.keeper.tools import KeeperTool, TryTool
from kohakuterrarium.studio.raising.keeper.within import stays_in


def by_keeper(raising: Any) -> Judge:
    """The judge for the keeper of ``raising``."""

    def judge(tool: Any, args: dict[str, Any], context: Any) -> bool:
        trial = raising.own_trial_folder()
        if isinstance(tool, TryTool):
            return trial is not None
        if isinstance(tool, KeeperTool):
            return True
        return _works_in(tool, args, context, [*raising.files.folders(), trial])

    return judge


def by_trial(
    folder: Callable[[], Path | None], own_tools: Callable[[], set[str]]
) -> Judge:
    """The judge for a creature on trial: its own tools, files and commands.

    ``folder`` is the one Studio made for it, None while it works in another.
    """

    def judge(tool: Any, args: dict[str, Any], context: Any) -> bool:
        trial = folder()
        if trial is None:
            return False
        return tool.tool_name in own_tools() or _works_in(tool, args, context, [trial])

    return judge


def _works_in(
    tool: Any, args: dict[str, Any], context: Any, given: list[Path | None]
) -> bool:
    """Whether the files a call writes, or the command it runs, stay in ``given``."""
    folders = [one for one in given if one is not None]
    if isinstance(tool, (ShellTool, PythonTool)):
        command = args.get("command") or args.get("code")
        at = Path(command_place(tool, context)[0])
        return isinstance(command, str) and stays_in(command, at, folders)
    declared = getattr(tool, "path_arguments", None) or {}
    paths = [args.get(name) for name, way in declared.items() if way == "write"]
    if not paths or not all(isinstance(one, str) and one for one in paths):
        return False
    places = [one.resolve() for one in folders]
    return all(
        any(resolve_tool_path(one, context).is_relative_to(place) for place in places)
        for one in paths
    )


__all__ = ["by_keeper", "by_trial"]
