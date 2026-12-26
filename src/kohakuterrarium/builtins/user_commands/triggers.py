"""``/triggers``: show what wakes the creature, and have it told something by the clock or by what happens."""

from typing import Any

from kohakuterrarium.builtins.command_words import Say
from kohakuterrarium.builtins.command_words.trigger import (
    next_text,
    time_text,
    trigger_kind,
    trigger_name,
)
from kohakuterrarium.builtins.user_commands.registry import register_user_command
from kohakuterrarium.errors import ConfigError
from kohakuterrarium.modules.trigger.times import (
    drop_agent_time,
    set_agent_time,
    time_of,
)
from kohakuterrarium.modules.trigger.when import is_happening, read_typed
from kohakuterrarium.modules.user_command.base import (
    BaseUserCommand,
    CommandLayer,
    UserCommandContext,
    UserCommandResult,
)

_SETS = ("every", "hourly", "daily", "when")
_USAGE = (
    "/triggers every 30m <text> | hourly 15 <text> | daily 09:00 on mon,thu <text> | "
    "when charging: <text> | remove <number>"
)


@register_user_command("triggers")
class TriggersCommand(BaseUserCommand):
    name = "triggers"
    aliases = ["trigger"]
    description = (
        "Show what wakes the creature, or tell it something at set times: "
        "every 30m <text> | hourly 15 <text> | daily 09:00 <text> | "
        "when charging: <text> | remove <number>"
    )
    layer = CommandLayer.AGENT

    async def _execute(
        self, args: str, context: UserCommandContext
    ) -> UserCommandResult:
        say = Say.to(context)
        agent = context.agent
        if agent is None:
            return UserCommandResult(error=say("There is no creature here."))
        if getattr(agent, "trigger_manager", None) is None:
            return UserCommandResult(output=say("This creature cannot use triggers."))
        verb, _, rest = args.strip().partition(" ")
        match verb.lower():
            case "":
                return UserCommandResult(output=_listed(say, agent))
            case "remove" if rest.strip():
                return await _remove(say, agent, rest.strip())
            case word if word in _SETS:
                return await _set(say, agent, args)
        return UserCommandResult(error=say.usage(say(_USAGE)))


def _timed(agent: Any) -> list[tuple[str, dict[str, Any]]]:
    """The names and times of its triggers that show when they fire, as they are numbered."""
    manager = agent.trigger_manager
    times = [
        (i.trigger_id, time_of(manager.get_trigger(i.trigger_id)))
        for i in manager.list()
    ]
    return [(name, time) for name, time in times if time is not None]


async def _set(say: Say, agent: Any, args: str) -> UserCommandResult:
    try:
        when, prompt = read_typed(args)
    except ConfigError:
        return UserCommandResult(error=say.usage(say(_USAGE)))
    if not prompt:
        return UserCommandResult(error=say.usage(say(_USAGE)))
    row = await set_agent_time(agent, when, prompt)
    times = time_text(when, say), next_text(row["at"], say)
    said = [" · ".join(filter(None, times)), prompt]
    if "daily_at" not in when and not is_happening(when):
        said.append(say("A time that comes while it works is left out."))
    return UserCommandResult(output="\n".join(said))


async def _remove(say: Say, agent: Any, which: str) -> UserCommandResult:
    timed = _timed(agent)
    found = next((one for one in timed if one[0] == which), None)
    if found is None and which.isdecimal() and 1 <= int(which) <= len(timed):
        found = timed[int(which) - 1]
    if found is None:
        return UserCommandResult(
            error=say("No timed check {which}; /triggers shows them", which=which)
        )
    name, time = found
    row = await drop_agent_time(agent, name)
    told = " · ".join(filter(None, (time_text(time, say), row["prompt"])))
    return UserCommandResult(output=say("Removed: {what}", what=told))


def _listed(say: Say, agent: Any) -> str:
    manager = agent.trigger_manager
    infos = manager.list()
    if not infos:
        return "\n".join([say("No active triggers."), say.usage(say(_USAGE))])
    lines, number = [say("Active triggers ({n}):", n=len(infos))], 0
    for info in infos:
        trigger = manager.get_trigger(info.trigger_id)
        name = trigger_name(info.trigger_id, info.trigger_type, say)
        kind = trigger_kind(info.trigger_type, say)
        time = time_of(trigger)
        if time is None:
            lines.append(
                "  -  " + (name if name.startswith(kind) else f"{name} · {kind}")
            )
            continue
        number += 1
        parts = (
            time_text(time, say),
            "" if name.startswith(kind) else name,
            next_text(manager.next_at(trigger), say),
            " ".join((trigger.prompt or "").split()),
        )
        lines.append(f"  {number}. " + " · ".join(filter(None, parts)))
    return "\n".join(lines)
