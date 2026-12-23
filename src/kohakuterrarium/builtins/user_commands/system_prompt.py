"""Show the agent's effective aggregated system prompt without modifying it."""

from kohakuterrarium.builtins.command_words import Say
from kohakuterrarium.builtins.user_commands.registry import register_user_command
from kohakuterrarium.modules.user_command.base import (
    BaseUserCommand,
    CommandLayer,
    UserCommandContext,
    UserCommandResult,
)


@register_user_command("system_prompt")
class SystemPromptCommand(BaseUserCommand):
    name = "system_prompt"
    aliases = ["sysprompt", "system-prompt"]
    description = "Show the creature's current effective system prompt (read-only)."
    layer = CommandLayer.AGENT

    async def _execute(
        self, args: str, context: UserCommandContext
    ) -> UserCommandResult:
        say = Say.to(context)
        agent = context.agent
        if agent is None:
            return UserCommandResult(error=say("No agent context."))
        get_prompt = getattr(agent, "get_system_prompt", None)
        if not callable(get_prompt):
            return UserCommandResult(
                error=say("This creature does not expose get_system_prompt.")
            )
        try:
            text = get_prompt() or ""
        except Exception as exc:
            return UserCommandResult(
                error=say("Failed to read system prompt: {error}", error=exc)
            )
        if not text.strip():
            return UserCommandResult(output=say("(system prompt is empty)"))
        return UserCommandResult(output=text)
