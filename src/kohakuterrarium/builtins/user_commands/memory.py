"""``/memory``: show and change the notes in the creature's memory."""

import re
from datetime import datetime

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
from kohakuterrarium.terrarium.creature.memory import (
    agent_change_memory,
    agent_earlier,
    agent_take_memory_over,
    read_memory,
)

# How much of a note stands in the list of all.
_SHOWN_CHARS = 1000
# What a verb that moves a note does to it: the place and what to say.
_MOVES = {
    "keep": (KEPT, "'{name}' is kept: later sessions have it too"),
    "share": (TEAM, "'{name}' is a team note: every creature of the graph has it"),
    "here": (SESSION, "'{name}' is only in this session now"),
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
        "keep <name> | here <name> | delete <name> | before <name> | back <name> [number] | clear | "
        "from <project>"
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
            case "set" | "delete" | "keep" | "share" | "here" if rest.strip():
                quoted, plain, text = _ARGS_RE.match(rest).groups()
                name = quoted or plain or ""
                return await _change(say, context.agent, verb, name, text)
            case "before" | "back" if rest.strip() and words not in notes.current():
                return await _earlier(say, context.agent, verb, rest)
            case "set" | "delete" | "keep" | "share" | "here":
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
        memory = await read_memory(context.agent)
        former = (memory["kept"] or {}).get("former") or []
        if verb == "from" and rest.strip():
            name = rest.strip().strip('"')
            one = next((o for o in former if name in (o["name"], o["folder"])), None)
            if one is None:
                return UserCommandResult(
                    error=say("There is no former project '{name}' here", name=name)
                )
            memory = await agent_take_memory_over(context.agent, one["folder"])
            former = []
        name = "" if verb == "from" else words.strip('"')
        shown = _show(say, memory["notes"], name)
        if not name and memory["gone"]:
            names = ", ".join(note["name"] for note in memory["gone"])
            said = "Deleted: {names}. /memory back <name> brings one back"
            shown.output += "\n\n" + say(said, names=names)
        if not name and (former or (memory["kept"] or {}).get("unread")):
            shown.output += _about_files(say, former, memory["kept"]["unread"])
        return shown


async def _earlier(say: Say, agent: object, verb: str, rest: str) -> UserCommandResult:
    """Show what a note said before, or save one of these texts again."""
    quoted, plain, number = _ARGS_RE.match(rest).groups()
    name = quoted or plain or ""
    memory = await read_memory(agent)
    rows = [*memory["notes"], *memory["gone"]]
    note = next((row for row in rows if row["name"] == name), None)
    if note is None:
        return UserCommandResult(error=say("There is no note '{name}'", name=name))
    texts = await agent_earlier(agent, name, note["where"])
    if not texts:
        nothing = say("Nothing is known of what '{name}' said before", name=name)
        return UserCommandResult(error=nothing)
    if verb == "back":
        at = int(number) if number.strip().isdecimal() else 1
        if not 1 <= at <= len(texts):
            usage = f"/memory back {say('<name>')} [1-{len(texts)}]"
            return UserCommandResult(error=say.usage(usage))
        return await _change(say, agent, "set", name, texts[at - 1]["text"], note)
    parts = []
    for i, one in reversed([*enumerate(texts, 1)]):
        facts = ", ".join(filter(None, (_day(one), _author(say, one["by"]))))
        parts.append(f"## {i}{f' ({facts})' if facts else ''}\n{one['text']}")
    parts.append(say("/memory back {name} [number] saves one of them again", name=name))
    return UserCommandResult(output="\n\n".join(parts))


async def _change(
    say: Say, agent: object, verb: str, name: str, text: str, gone: dict | None = None
) -> UserCommandResult:
    """Do what ``verb`` says with a note; ``gone`` tells where a deleted one was."""
    if verb == "set" and not text.strip():
        return UserCommandResult(error=say("What should '{name}' say?", name=name))
    notes = (await read_memory(agent))["notes"]
    same = [note for note in notes if note["name"] == name]
    if verb == "here":  # the one that is not in the session yet
        same.sort(key=lambda note: note["where"] == SESSION)
    note = next(iter(same), None)
    if note is None and verb != "set":
        return UserCommandResult(error=say("There is no note '{name}'", name=name))
    where = (note or gone or {"where": SESSION})["where"]
    if verb in _MOVES:
        where, moved = _MOVES[verb]
        text = note["text"]
        if note["where"] == where:
            return UserCommandResult(output=say(moved, name=name))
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
    said = [say(_DONE[where][0 if verb == "set" else 1], name=name)]
    for one in newer["stale"]:
        still = "'{words}' still stands in '{name}'"
        said.append(say(still, words=one["words"], name=one["name"]))
    return UserCommandResult(output="\n".join(said))


def _about_files(say: Say, former: list[dict], unread: list[str]) -> str:
    """What to know of the folder of the kept notes, behind the list of them."""
    lines = [
        say(
            "{name} had {n} kept notes, and its folder is gone. If it is this project "
            "under its former name: /memory from {name}",
            name=one["name"],
            n=one["notes"],
        )
        for one in former
    ]
    if unread:
        said = "Not read, too large or no text: {files}"
        lines.append(say(said, files=", ".join(unread)))
    return "\n\n" + "\n".join(lines)


def _author(say: Say, by: str) -> str:
    if by == USER:
        return say("you")
    if by.startswith("subagent:"):
        return say("sub-agent {name}", name=by.partition(":")[2])
    return say(author_name(by))


def _day(note: dict) -> str:
    """The day of a note's last change; empty for today and when nobody knows it."""
    day = datetime.fromtimestamp(note["at"]).date()
    known = note["at"] and day != datetime.now().date()
    return day.isoformat() if known else ""


def _show(say: Say, notes: list[dict], name: str) -> UserCommandResult:
    if name:
        note = next((note for note in notes if note["name"] == name), None)
        if note is None:
            return UserCommandResult(error=say("There is no note '{name}'", name=name))
        return UserCommandResult(output=note["text"])
    if not notes:
        return UserCommandResult(output=say("The memory is empty"))
    parts = []
    # the newest last, where a terminal ends
    for note in reversed(notes):
        who = _author(say, note["by"])
        shared = note["where"] != SESSION
        place = say(note["where"]) if shared else ""
        facts = ", ".join(filter(None, (place, _day(note), who)))
        head = f"## {note['name']}{f' ({facts})' if facts else ''}"
        text = note["text"]
        if len(text) > _SHOWN_CHARS:
            more = say(
                "[{n} characters in all: /memory {name}]",
                n=f"{len(text):,}",
                name=note["name"],
            )
            text = f"{text[:_SHOWN_CHARS].rstrip()}...\n{more}"
        parts.append(f"{head}\n{text}")
    return UserCommandResult(output="\n\n".join(parts))
