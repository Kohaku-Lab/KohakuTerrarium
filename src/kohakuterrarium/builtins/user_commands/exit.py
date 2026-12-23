"""Request an immediate terminal exit or return web confirmation data."""

from kohakuterrarium.builtins.command_words import Say
from kohakuterrarium.builtins.user_commands.registry import register_user_command
from kohakuterrarium.modules.user_command.base import (
    BaseUserCommand,
    CommandLayer,
    UserCommandContext,
    UserCommandResult,
    ui_confirm,
)


@register_user_command("exit")
class ExitCommand(BaseUserCommand):
    name = "exit"
    aliases = ["quit", "q"]
    description = "Exit the session"
    layer = CommandLayer.INPUT

    async def _execute(
        self, args: str, context: UserCommandContext
    ) -> UserCommandResult:
        say = Say.to(context)
        if not context.in_terminal:
            return UserCommandResult(
                output=say(
                    "There is no terminal to leave here. The session runs on the "
                    "server and goes on when you close this page; stop it from the "
                    "session list."
                )
            )

        # Interactive terminal modules own their exit flag and do not require confirmation.
        if context.input_module and hasattr(context.input_module, "_exit_requested"):
            context.input_module._exit_requested = True
            return UserCommandResult(output="")

        # Frontends without an exit flag need a confirmation payload.
        return UserCommandResult(
            output=say("Exiting session."),
            data=ui_confirm(
                say("Are you sure you want to exit this session?"),
                action="exit",
                action_args="--force",
            ),
        )
