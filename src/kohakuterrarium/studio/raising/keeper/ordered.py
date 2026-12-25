"""What runs without a question while a creature is raised.

The user ordered the creature: what stays in its folder, and in the folder Studio made
for its trial, was asked for. What the keeper changes there is marked and taken back
with one press.
"""

from pathlib import Path
from typing import Any

from kohakuterrarium.builtins.plugins.permgate.ordered import Judge
from kohakuterrarium.modules.tool.base import resolve_tool_path
from kohakuterrarium.studio.raising.keeper.tools import KeeperTool, TryTool


def by_keeper(raising: Any) -> Judge:
    """The judge for the keeper of ``raising``."""

    def judge(tool: Any, args: dict[str, Any], context: Any) -> bool:
        trial = raising.own_trial_folder()
        if isinstance(tool, TryTool):
            return trial is not None
        if isinstance(tool, KeeperTool):
            return True
        return _writes_in(tool, args, context, [raising.folder, trial])

    return judge


def by_trial(raising: Any) -> Judge:
    """The judge for the creature on trial: its own tools, and files it writes."""

    def judge(tool: Any, args: dict[str, Any], context: Any) -> bool:
        trial = raising.own_trial_folder()
        if trial is None:
            return False
        own = {one.name for one in context.agent.config.tools if one.type == "custom"}
        return tool.tool_name in own or _writes_in(tool, args, context, [trial])

    return judge


def _writes_in(
    tool: Any, args: dict[str, Any], context: Any, folders: list[Path | None]
) -> bool:
    """Whether every file the call writes lies in one of ``folders``."""
    declared = getattr(tool, "path_arguments", None) or {}
    paths = [args.get(name) for name, way in declared.items() if way == "write"]
    if not paths or not all(isinstance(one, str) and one for one in paths):
        return False
    places = [one.resolve() for one in folders if one is not None]
    return all(
        any(resolve_tool_path(one, context).is_relative_to(place) for place in places)
        for one in paths
    )


__all__ = ["by_keeper", "by_trial"]
