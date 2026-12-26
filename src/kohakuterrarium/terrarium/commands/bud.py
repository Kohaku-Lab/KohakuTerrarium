"""Let the focused creature become two, and take the second one back."""

import shlex
from typing import Any

from kohakuterrarium.builtins.command_words import Say
from kohakuterrarium.builtins.user_commands.registry import register_user_command
from kohakuterrarium.builtins.user_commands.stop import _resolve_target
from kohakuterrarium.errors import KTError
from kohakuterrarium.llm.profiles.access import supports_becoming_two
from kohakuterrarium.modules.user_command.base import (
    BaseUserCommand,
    CommandLayer,
    UserCommandContext,
    UserCommandResult,
)
from kohakuterrarium.terrarium.budding.bud import folder_of, refusal

# By what ``terrarium.budding.bud.refusal`` says.
CANNOT = {
    "outside": "{name} is an agent outside KohakuTerrarium. Its conversation is not here, "
    "so it cannot become two.",
    "program": "{name} is run by another program, which keeps the conversation itself. It "
    "cannot be copied, so {name} cannot become two.",
    "unsaved": "{name} has no saved session, so it cannot become two.",
}


def parse_bud(args: str) -> dict[str, Any]:
    """``--same`` and ``--name NAME`` in front, then what is said to the bud."""
    asked: dict[str, Any] = {}
    rest = (args or "").strip()
    while rest.startswith("--"):
        word, _, after = rest.partition(" ")
        if word == "--same":
            asked["folder"], rest = "same", after.strip()
        elif word == "--name" and after.strip():
            try:
                asked["name"] = shlex.split(after)[0]
            except ValueError:
                asked["name"] = after.split()[0]
            quoted = after.lstrip()[:1] in "\"'"
            rest = after.lstrip()[len(asked["name"]) + 2 * quoted :].strip()
        else:
            break
    return {**asked, "task": rest}


@register_user_command("bud")
class BudCommand(BaseUserCommand):
    name = "bud"
    aliases = []
    description = "Let this creature become two: the second goes on with the same past"
    layer = CommandLayer.AGENT
    needs_engine = True

    def is_offered(self, agent: Any) -> bool:
        return supports_becoming_two(agent)

    async def _execute(
        self, args: str, context: UserCommandContext
    ) -> UserCommandResult:
        say = Say.to(context)
        original = _resolve_target("", context)
        if original is None:
            return UserCommandResult(error=say("There is no creature here."))
        if why := refusal(original):
            return UserCommandResult(error=say(CANNOT[why], name=original.name))
        engine = context.extra["engine"]
        try:
            made = await engine.bud(original, **parse_bud(args))
        except KTError as exc:
            return UserCommandResult(error=str(exc))
        own = made.descent.own
        said = [
            say(
                "{name} is there now. It knows all that {of} knows, and goes on by "
                "itself.",
                name=made.name,
                of=original.name,
            )
        ]
        if own is None:
            said.append(
                say(
                    "Both work in {folder} and change the same files.",
                    folder=folder_of(made),
                )
            )
        else:
            said.append(
                say(
                    "It works in a copy of the project of its own: {folder}, branch "
                    "{branch}.",
                    folder=own.folder,
                    branch=own.branch,
                )
            )
        return UserCommandResult(output="\n".join(said))


@register_user_command("give-back")
class GiveBackCommand(BaseUserCommand):
    name = "give-back"
    aliases = ["give_back"]
    description = (
        "Have this bud tell the creature it came from what it learned, and leave"
    )
    layer = CommandLayer.AGENT
    needs_engine = True

    async def _execute(
        self, args: str, context: UserCommandContext
    ) -> UserCommandResult:
        say = Say.to(context)
        bud = _resolve_target(args, context)
        if bud is None:
            return UserCommandResult(error=say("There is no creature here."))
        if bud.descent is None:
            return UserCommandResult(error=say("{name} is no bud.", name=bud.name))
        try:
            original = await context.extra["engine"].give_back(bud)
        except KTError as exc:
            return UserCommandResult(error=str(exc))
        return UserCommandResult(
            output=say(
                "{name} writes down what {of} should know, and leaves after that.",
                name=bud.name,
                of=original.name,
            )
        )
