"""The sandbox of a creature, holding here what it holds."""

from pathlib import Path
from typing import Any

from kohakuterrarium.builtins.plugins.sandbox.plugin import SandboxPlugin
from kohakuterrarium.modules.plugin.base import PluginBlockError, PluginContext


class Checks:
    """The sandboxes that hold one call: that of a creature, then that of a sub-agent."""

    def __init__(self, boxes: list[dict[str, Any]], context: Any, folder: Path) -> None:
        self._context = context
        self._boxes = [SandboxPlugin(options) for options in boxes]
        for box in self._boxes:
            box._context = PluginContext(agent_name="", working_dir=folder)

    async def admit(self, tool: Any, args: dict, context: Any) -> dict[str, Any]:
        """Raise what refuses the call; give the tool the runner that holds programs."""
        for box in self._boxes:
            changed = await box.pre_tool_execute(
                args, tool_name=tool.tool_name, tool=tool, context=context
            )
            args = changed or args
            context.runtime_services.update(box.runtime_services(context))
        return args

    def reads(self, path: Path) -> None:
        """Raise when a file may not be read."""
        for box in self._boxes:
            for _, reason in box._path_denials(path, "read", box._live_cwd()):
                raise PluginBlockError(f"SandboxViolation[fs_read]: {reason}")


def checks_of(boxes: list[dict], context: Any, folder: Path | None = None) -> Checks:
    """The checks of ``boxes``, the options of each sandbox, for a call or a folder."""
    return Checks(boxes, context, folder or context.working_dir)


__all__ = ["Checks", "checks_of"]
