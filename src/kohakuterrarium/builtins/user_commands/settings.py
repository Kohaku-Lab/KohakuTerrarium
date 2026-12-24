"""Provide a settings entry point and a fallback for unsupported frontends."""

from kohakuterrarium.builtins.command_words import Say
from kohakuterrarium.builtins.user_commands.registry import register_user_command
from kohakuterrarium.modules.user_command.base import (
    BaseUserCommand,
    CommandLayer,
    UserCommandContext,
    UserCommandResult,
    ui_notify,
)
from kohakuterrarium.utils.config_dir import config_dir


@register_user_command("settings")
class SettingsCommand(BaseUserCommand):
    name = "settings"
    aliases = ["config"]
    description = "Open the interactive settings overlay (keys, providers, models, MCP)"
    layer = CommandLayer.INPUT

    async def _execute(
        self, args: str, context: UserCommandContext
    ) -> UserCommandResult:
        say = Say.to(context)
        if not context.in_terminal:
            return UserCommandResult(
                output=say(
                    "The settings overlay needs a terminal. "
                    "Here, open the Settings page of the app."
                )
            )

        # The Rich CLI intercepts this command, so execution indicates a frontend
        # without an overlay and must return an actionable fallback.
        return UserCommandResult(
            output=say(
                "Settings overlay is only available in the Rich CLI.\n"
                "Use `kt config` from the shell for the same mutations, or\n"
                "edit {files} directly.",
                files=config_dir() / "*.yaml",
            ),
            data=ui_notify(
                say("Settings overlay unavailable in this frontend"), level="warning"
            ),
        )
