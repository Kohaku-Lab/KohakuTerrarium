"""``/more``: go on beyond the money limit that ended the turn."""

from kohakuterrarium.builtins.command_words import Say
from kohakuterrarium.builtins.command_words.turn_error import ASK_AGAIN
from kohakuterrarium.modules.user_command.base import (
    BaseUserCommand,
    CommandLayer,
    UserCommandContext,
    UserCommandResult,
)


class MoreCommand(BaseUserCommand):
    """Allow as much again as the limit, and have the creature go on."""

    name = "more"
    description = "Go on beyond the money limit that ended the turn"
    layer = CommandLayer.AGENT

    async def _execute(
        self, args: str, context: UserCommandContext
    ) -> UserCommandResult:
        say = Say.to(context)
        agent = context.agent
        goes_on = agent is not None and agent.has_open_work
        if agent is not None and agent.allow_more():
            said = "The creature goes on." if goes_on else ASK_AGAIN
            return UserCommandResult(output=say(said))
        team = getattr(agent, "team_money", None)
        if team is not None and (name := team.held_by()):
            told = "The money limit of {name} is reached. Allow more there."
            return UserCommandResult(output=say(told, name=name))
        return UserCommandResult(
            output=say("The money limit is not reached, so nothing was changed.")
        )


__all__ = ["MoreCommand"]
