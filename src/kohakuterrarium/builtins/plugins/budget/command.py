"""``/more``: go on beyond the money limit that ended the turn."""

from kohakuterrarium.builtins.command_words import Say
from kohakuterrarium.builtins.command_words.away import said_unanswered
from kohakuterrarium.builtins.command_words.turn_error import GOES_ON
from kohakuterrarium.errors import UnansweredError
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
        try:
            raised = agent is not None and await agent.allow_more()
        except UnansweredError as exc:
            return UserCommandResult(error=said_unanswered(say, exc))
        if raised:
            if goes_on:
                return UserCommandResult(output=say("The creature goes on."))
            manager = agent.subagent_manager
            newest = next(iter(manager.sides()), {})
            if newest.get("way_on") == "more":
                await manager.side_goes_on(newest["job_id"])
                _, meta = manager.side_conversation(newest["job_id"])
                return UserCommandResult(
                    output=say(GOES_ON, title=meta["title"]),
                    data={"type": "side_conversation", **meta, "told": True},
                )
            return UserCommandResult(output=say("More is allowed. Ask again."))
        team = getattr(agent, "team_money", None)
        if team is not None and (name := team.held_by()):
            told = "The money limit of {name} is reached. Allow more there."
            return UserCommandResult(output=say(told, name=name))
        return UserCommandResult(
            output=say("The money limit is not reached, so nothing was changed.")
        )


__all__ = ["MoreCommand"]
