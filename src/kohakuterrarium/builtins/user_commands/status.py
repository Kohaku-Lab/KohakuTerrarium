"""Show the agent's model, conversation, tools, jobs, and compaction status."""

from rich.cells import cell_len

from kohakuterrarium.builtins.command_words import Say
from kohakuterrarium.builtins.user_commands.registry import register_user_command
from kohakuterrarium.core.shown_name import shown_name
from kohakuterrarium.core.tools.switch import usable_tools
from kohakuterrarium.modules.user_command.base import (
    BaseUserCommand,
    CommandLayer,
    UserCommandContext,
    UserCommandResult,
    ui_info_panel,
)


@register_user_command("status")
class StatusCommand(BaseUserCommand):
    name = "status"
    aliases = ["info"]
    description = "Show the status of the creature and its session"
    layer = CommandLayer.AGENT

    async def _execute(
        self, args: str, context: UserCommandContext
    ) -> UserCommandResult:
        say = Say.to(context)
        if not context.agent:
            return UserCommandResult(error=say("There is no creature here."))

        agent = context.agent
        model = agent.llm_identifier() or getattr(agent.llm, "model", "") or "unknown"
        msgs = len(agent.controller.conversation.get_messages())
        tools = usable_tools(agent)
        running_jobs = len(agent.executor.get_running_jobs())
        compacting = (
            agent.compact_manager.is_compacting if agent.compact_manager else False
        )

        fields = [
            {
                "key": say("Agent"),
                "value": shown_name(agent),
            },
            {"key": say("Model"), "value": model},
            {"key": say("Messages"), "value": str(msgs)},
            {"key": say("Tools"), "value": str(tools)},
            {"key": say("Running jobs"), "value": str(running_jobs)},
            {"key": say("Compacting"), "value": say("yes" if compacting else "no")},
        ]

        # Chinese, Japanese and Korean letters are two columns wide.
        lines = [
            f"{f['key']}{' ' * (14 - cell_len(f['key']))} {f['value']}" for f in fields
        ]

        return UserCommandResult(
            output="\n".join(lines),
            data=ui_info_panel(say("Agent Status"), fields),
        )
