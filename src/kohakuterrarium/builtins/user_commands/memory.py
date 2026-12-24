"""``/memory``: show and change the notes in the creature's memory."""

import re

from kohakuterrarium.builtins.command_words import Say
from kohakuterrarium.builtins.user_commands.registry import register_user_command
from kohakuterrarium.core.memory.model import KEPT, SESSION, TEAM, TOOL_NAME, USER
from kohakuterrarium.core.memory.render import author_name
from kohakuterrarium.core.memory.store import notes_of
from kohakuterrarium.modules.user_command.base import (
    BaseUserCommand,
    CommandLayer,
    UserCommandContext,
    UserCommandResult,
)
from kohakuterrarium.terrarium.creature.memory import agent_change_memory, read_memory

# What a verb that moves a note does to it: the place and what to say.
_MOVES = {
    "keep": (KEPT, "'{name}' is kept: later sessions have it too"),
    "share": (TEAM, "'{name}' is a team note: every creature of the graph has it"),
}

# What is said once a note is saved, and once it is deleted.
_DONE = {
    SESSION: ("Saved note '{name}'", "Deleted note '{name}'"),
    TEAM: ("Saved team note '{name}'", "Deleted team note '{name}'"),
    KEPT: ("Saved kept note '{name}'", "Deleted kept note '{name}'"),
}
# What /memory clear leaves.
_STAY = (
    (TEAM, "{n} team note stays", "{n} team notes stay"),
    (KEPT, "{n} kept note stays", "{n} kept notes stay"),
)

# A name of several words stands in quotes.
_ARGS_RE = re.compile(r"\s*(?:\"([^\"]*)\"|(\S+))\s*(.*)", re.DOTALL)


@register_user_command(TOOL_NAME)
class MemoryCommand(BaseUserCommand):
    name = TOOL_NAME
    aliases = ["scratchpad", "pad"]
    description = (
        "Show or change the memory: [name] | set <name> <text> | share <name> | "
        "keep <name> | delete <name> | clear"
    )
    layer = CommandLayer.AGENT

    async def _execute(
        self, args: str, context: UserCommandContext
    ) -> UserCommandResult:
        say = Say.to(context)
        notes = notes_of(context.agent)
        if notes is None:
            return UserCommandResult(error=say("no focused creature"))
        words = args.strip()
        verb, _, rest = words.partition(" ")
        match verb:
            case "set" | "delete" | "keep" | "share" if rest.strip():
                quoted, plain, text = _ARGS_RE.match(rest).groups()
                name = quoted or plain or ""
                return await _change(say, context.agent, verb, name, text)
            case "set" | "delete" | "keep" | "share":
                usage = f"/{self.name} {verb} {say('<name>')}"
                if verb == "set":
                    usage += f" {say('<text>')}"
                return UserCommandResult(error=say.usage(usage))
            case "clear" if not rest.strip():
                names = list(notes.current())
                for name in names:
                    await agent_change_memory(context.agent, name, None)
                left = [n["where"] for n in (await read_memory(context.agent))["notes"]]
                said = [say.many(len(names), "Deleted {n} note", "Deleted {n} notes")]
                for place, one, more in _STAY:
                    if place in left:
                        said.append(say.many(left.count(place), one, more))
                return UserCommandResult(output="; ".join(said))
        return _show(say, (await read_memory(context.agent))["notes"], words.strip('"'))


async def _change(
    say: Say, agent: object, verb: str, name: str, text: str
) -> UserCommandResult:
    if verb == "set" and not text.strip():
        return UserCommandResult(error=say("What should '{name}' say?", name=name))
    notes = (await read_memory(agent))["notes"]
    note = next((note for note in notes if note["name"] == name), None)
    if note is None and verb != "set":
        return UserCommandResult(error=say("There is no note '{name}'", name=name))
    where = note["where"] if note else SESSION
    if verb in _MOVES:
        where, moved = _MOVES[verb]
        text = note["text"]
    base = note["change_id"] if note else ""
    text = None if verb == "delete" else text
    try:
        newer = await agent_change_memory(agent, name, text, base, where)
    except ValueError as exc:
        return UserCommandResult(error=str(exc))
    if newer["conflict"]:
        return UserCommandResult(
            error=say(
                "Not done: '{name}' says something else already:\n{text}",
                name=name,
                text=newer["conflict"]["text"],
            )
        )
    if verb in _MOVES:
        return UserCommandResult(output=say(moved, name=name))
    done = _DONE[where][0 if verb == "set" else 1]
    return UserCommandResult(output=say(done, name=name))


def _author(say: Say, by: str) -> str:
    if by == USER:
        return say("you")
    if by.startswith("subagent:"):
        return say("sub-agent {name}", name=by.partition(":")[2])
    return say(author_name(by))


def _show(say: Say, notes: list[dict], name: str) -> UserCommandResult:
    if name:
        note = next((note for note in notes if note["name"] == name), None)
        if note is None:
            return UserCommandResult(error=say("There is no note '{name}'", name=name))
        return UserCommandResult(output=note["text"])
    if not notes:
        return UserCommandResult(output=say("The memory is empty"))
    parts = []
    for note in notes:
        who = _author(say, note["by"])
        facts = ", ".join(
            filter(None, ("" if note["where"] == SESSION else say(note["where"]), who))
        )
        head = f"## {note['name']}{f' ({facts})' if facts else ''}"
        parts.append(f"{head}\n{note['text']}")
    return UserCommandResult(output="\n\n".join(parts))
