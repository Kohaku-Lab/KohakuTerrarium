"""``/persistent``: the user's switch for persistent mode on the focused creature."""

from typing import Any

from kohakuterrarium.modules.user_command.base import (
    BaseUserCommand,
    CommandLayer,
    UserCommandContext,
    UserCommandResult,
)

_USAGE = "usage: /persistent [on|off|status]"


class PersistentCommand(BaseUserCommand):
    """Turn persistent mode on or off, or show what it has scheduled."""

    name = "persistent"
    aliases: list[str] = []
    description = "Persistent mode: keep working until the task is done (on/off/status)"
    layer = CommandLayer.AGENT
    override = False

    def __init__(self, plugin: Any) -> None:
        super().__init__()
        self._plugin = plugin

    async def _execute(
        self, args: str, context: UserCommandContext
    ) -> UserCommandResult:
        match (args or "").strip().lower():
            case "on":
                return UserCommandResult(output=self._plugin.set_mode(True))
            case "off":
                return UserCommandResult(output=self._plugin.set_mode(False))
            case "" | "status":
                return UserCommandResult(output=self._plugin.status())
            case _:
                return UserCommandResult(error=_USAGE)
