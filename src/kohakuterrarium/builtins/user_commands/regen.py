"""Regenerate the last assistant response with the current agent settings."""

from kohakuterrarium.builtins.command_words import Say
from kohakuterrarium.builtins.user_commands.registry import register_user_command
from kohakuterrarium.modules.user_command.base import (
    BaseUserCommand,
    CommandLayer,
    UserCommandContext,
    UserCommandResult,
)


@register_user_command("regen")
class RegenCommand(BaseUserCommand):
    name = "regen"
    aliases = ["regenerate", "retry"]
    description = "Regenerate the last assistant response with current settings"
    layer = CommandLayer.AGENT

    async def _execute(
        self, args: str, context: UserCommandContext
    ) -> UserCommandResult:
        say = Say.to(context)
        if not context.agent:
            return UserCommandResult(error=say("There is no creature here."))
        await context.wake_for_rerun()
        await context.agent.regenerate_last_response()
        return UserCommandResult(output=say("Regenerating last response..."))
