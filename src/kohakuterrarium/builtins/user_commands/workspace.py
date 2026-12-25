"""Show or change the agent workspace through its workspace controller."""

from kohakuterrarium.builtins.command_words import Say
from kohakuterrarium.builtins.user_commands.registry import register_user_command
from kohakuterrarium.errors import WorkspaceMoveError
from kohakuterrarium.modules.user_command.base import (
    BaseUserCommand,
    CommandLayer,
    UserCommandContext,
    UserCommandResult,
)


@register_user_command("workspace")
class WorkspaceCommand(BaseUserCommand):
    name = "workspace"
    aliases = ["pwd", "cwd"]
    description = "Show or switch the creature's working directory: /workspace [<path>]"
    layer = CommandLayer.AGENT

    async def _execute(
        self, args: str, context: UserCommandContext
    ) -> UserCommandResult:
        say = Say.to(context)
        agent = context.agent
        if agent is None:
            return UserCommandResult(error=say("There is no creature here."))
        ws = getattr(agent, "workspace", None)
        if ws is None:
            return UserCommandResult(
                error=say("The working folder of this creature cannot be switched.")
            )
        path = (args or "").strip()
        if not path:
            return UserCommandResult(
                output=say("Working directory: {path}", path=ws.get())
            )
        open_folders = context.extra.get("open_folders")
        if open_folders is not None:
            judged = open_folders.judge([path])
            if judged.refusals[0]:
                return UserCommandResult(error=judged.message)
            path = judged.paths[0]
        try:
            applied = ws.set(path)
        except WorkspaceMoveError:
            raise
        except (OSError, RuntimeError, ValueError) as exc:
            return UserCommandResult(error=str(exc))
        return UserCommandResult(output=say("Working directory → {path}", path=applied))
