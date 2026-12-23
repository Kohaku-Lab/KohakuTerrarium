"""Start the focused creature or resolve and start a named creature."""

from kohakuterrarium.builtins.command_words import Say
from kohakuterrarium.builtins.user_commands.registry import register_user_command
from kohakuterrarium.builtins.user_commands.stop import _resolve_target
from kohakuterrarium.modules.user_command.base import (
    BaseUserCommand,
    CommandLayer,
    UserCommandContext,
    UserCommandResult,
)


@register_user_command("start")
class StartCommand(BaseUserCommand):
    name = "start"
    aliases = []
    description = "Start a stopped creature"
    layer = CommandLayer.AGENT
    needs_engine = True

    async def _execute(
        self, args: str, context: UserCommandContext
    ) -> UserCommandResult:
        say = Say.to(context)
        target = _resolve_target(args, context)
        if target is None:
            return UserCommandResult(
                error=say("unknown creature: {name}", name=args.strip() or "focus")
            )
        if target.is_running:
            return UserCommandResult(
                output=say("{name} is already running", name=target.name)
            )
        try:
            await target.start()
        except Exception as e:  # pragma: no cover
            return UserCommandResult(error=say("start failed: {error}", error=e))
        return UserCommandResult(output=say("Started {name}", name=target.name))
