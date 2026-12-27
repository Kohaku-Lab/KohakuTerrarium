"""The tools of the keeper. They work on the creature its session belongs to."""

from typing import Any

from kohakuterrarium.errors import KTError
from kohakuterrarium.modules.tool.base import BaseTool, ToolContext, ToolResult
from kohakuterrarium.studio.raising.keeper.desk import DESK_KEY, KeeperDesk
from kohakuterrarium.studio.raising.keeper.offers import KINDS


class KeeperTool(BaseTool):
    """A tool that needs the desk of the keeper."""

    works = "off"
    needs_context = True
    name = ""
    about = ""
    properties: dict[str, dict[str, Any]] = {}
    required: tuple[str, ...] = ()
    reads = False
    # What looks at the creature or runs it waits for the files written before it.
    is_concurrency_safe = False
    # Whether what is raised may be a team, and how the tool is told which member.
    of_a_team = False
    one_of: dict[str, Any] = {}

    @property
    def tool_name(self) -> str:
        return self.name

    @property
    def description(self) -> str:
        return self.about

    def get_parameters_schema(self) -> dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                **self.properties,
                **(self.one_of if self.of_a_team else {}),
            },
            "required": list(self.required),
        }

    def only_reads(self, args: dict[str, Any], context: Any = None) -> bool:
        return self.reads

    async def _execute(
        self, args: dict[str, Any], *, context: ToolContext | None = None
    ) -> ToolResult:
        environment = getattr(context, "environment", None)
        desk = environment.get(DESK_KEY) if environment is not None else None
        if desk is None:
            return ToolResult(error="Only the keeper of Studio has a creature to raise")
        try:
            result = await self.use(desk, args)
        except (KTError, OSError, ValueError) as exc:
            return ToolResult(error=str(exc))
        return result if isinstance(result, ToolResult) else ToolResult(output=result)

    async def use(self, desk: KeeperDesk, args: dict[str, Any]) -> ToolResult | str:
        raise NotImplementedError


def _member(about: str) -> dict[str, Any]:
    return {"creature": {"type": "string", "description": f"In a team: {about}"}}


class LookAtCreature(KeeperTool):
    name = "look_at_creature"
    about = (
        "Show the files of the creature you raise, what it can do with them and what is "
        "wrong. Use it before the first change and after every one."
    )
    reads = True
    one_of = _member("the one to see; without it the team and its files")

    async def use(self, desk: KeeperDesk, args: dict[str, Any]) -> str:
        return await desk.look(_text(args, "creature"))


class FindParts(KeeperTool):
    name = "find_parts"
    about = (
        "List what a creature can be given: tools, sub-agents, triggers, plugins, "
        "creatures to descend from, models. Use it before you write code of your own."
    )
    properties = {
        "kind": {"type": "string", "enum": list(KINDS)},
        "words": {"type": "string", "description": "Only entries with all these words"},
    }
    required = ("kind",)
    reads = True
    is_concurrency_safe = True

    async def use(self, desk: KeeperDesk, args: dict[str, Any]) -> ToolResult | str:
        kind = str(args.get("kind") or "")
        if kind not in KINDS:
            return ToolResult(error=f"kind is one of: {', '.join(KINDS)}")
        return await desk.offers(kind, str(args.get("words") or ""))


class TryCreature(KeeperTool):
    name = "try_creature"
    about = (
        "Send the creature one message as its user would and read what it did. Use it "
        "after a change to see that the creature does what was asked."
    )
    properties = {
        "message": {"type": "string", "description": "What its user would write"},
        "fresh": {
            "type": "boolean",
            "description": "Begin a new conversation first. The user sees the old one end",
        },
    }
    required = ("message",)
    one_of = _member("who gets the message; without it the first one")

    async def use(self, desk: KeeperDesk, args: dict[str, Any]) -> ToolResult:
        message, creature = _text(args, "message"), _text(args, "creature")
        if not message:
            return ToolResult(error="message is empty")
        return await desk.say(message, creature, fresh=args.get("fresh") is True)


class TryTool(KeeperTool):
    name = "try_tool"
    about = (
        "Call a tool you wrote for the creature once, without a model. Use it when a tool "
        "file is new or changed, before try_creature."
    )
    properties = {
        "tool": {"type": "string", "description": "Its name in the config"},
        "args": {"type": "object", "description": "The arguments of the call"},
    }
    required = ("tool",)
    one_of = _member("whose tool it is; without it that of the first one")
    runs_code = True

    async def use(self, desk: KeeperDesk, args: dict[str, Any]) -> ToolResult:
        given = args.get("args") or {}
        if not isinstance(given, dict):
            return ToolResult(error="args is an object")
        return await desk.use_tool(
            str(args.get("tool") or ""), given, _text(args, "creature")
        )


class WorkIn(KeeperTool):
    name = "work_in"
    about = (
        "Have the trial work in a folder of the user. Use it when they answered `ask` "
        "with the folder it is for."
    )
    properties = {"folder": {"type": "string", "description": "Its whole path"}}
    required = ("folder",)

    async def use(self, desk: KeeperDesk, args: dict[str, Any]) -> str:
        return await desk.work_in(str(args.get("folder") or ""))


class NameCreature(KeeperTool):
    name = "name_creature"
    about = (
        "Give the creature its name and one line about it, and its folder the same name. "
        "Use it once you know what it is for."
    )
    properties = {
        "name": {
            "type": "string",
            "description": "Short, lower case, words joined with -",
        },
        "description": {
            "type": "string",
            "description": (
                "What it does in one line, and what it expects in the folder it works in "
                "when it reads something there; in the language of the user"
            ),
        },
    }
    required = ("name", "description")
    one_of = _member("the one to name; without it the team")

    async def use(self, desk: KeeperDesk, args: dict[str, Any]) -> str:
        return await desk.rename(
            _text(args, "name"), _text(args, "description"), _text(args, "creature")
        )


class AddCreature(KeeperTool):
    name = "add_creature"
    about = (
        "Raise one creature more beside the others, as a team with them. Use it when a "
        "wish is work of its own: done at the same time, or by one that is not to see "
        "what the others see. Not for one more skill - give the creature a tool"
    )
    properties = {
        "name": {
            "type": "string",
            "description": "By what it does: short, lower case, words joined with -",
        },
        "description": {
            "type": "string",
            "description": "What it does in one line, in the language of the user",
        },
        "uses": {
            "type": "string",
            "description": (
                "A creature that is there already, as `find_parts` names it; without it "
                "an empty one is made"
            ),
        },
        "channels": {
            "type": "array",
            "items": {"type": "string"},
            "description": (
                "Where it listens and writes; a new name makes a channel for all. "
                "Without it, where the first one writes"
            ),
        },
    }
    required = ("name", "description")

    async def use(self, desk: KeeperDesk, args: dict[str, Any]) -> ToolResult | str:
        channels = args.get("channels") or []
        if not isinstance(channels, list):
            return ToolResult(error="channels is a list of names")
        return await desk.add(
            _text(args, "name"),
            _text(args, "description"),
            _text(args, "uses"),
            [str(one) for one in channels],
        )


class RemoveCreature(KeeperTool):
    name = "remove_creature"
    about = (
        "Take a creature out of the team. Use it when the user does not want it or "
        "another one does its work. Its files stay in the workspace."
    )
    properties = {"name": {"type": "string", "description": "Its name in the team"}}
    required = ("name",)

    async def use(self, desk: KeeperDesk, args: dict[str, Any]) -> str:
        return await desk.remove(_text(args, "name"))


class ReadGuide(KeeperTool):
    name = "read_guide"
    about = (
        "Read the documentation of KT, or search it. Use it when a config field, a "
        "trigger or a plugin is not clear to you."
    )
    properties = {
        "page": {"type": "string", "description": "guides/creatures, reference/…"},
        "search": {"type": "string", "description": "Words to look for instead"},
    }
    reads = True
    is_concurrency_safe = True

    async def use(self, desk: KeeperDesk, args: dict[str, Any]) -> str:
        return await desk.guide(
            str(args.get("page") or ""), str(args.get("search") or "")
        )


def _text(args: dict[str, Any], name: str) -> str:
    return str(args.get(name) or "").strip()


__all__ = [
    "AddCreature",
    "FindParts",
    "KeeperTool",
    "LookAtCreature",
    "NameCreature",
    "ReadGuide",
    "RemoveCreature",
    "TryCreature",
    "TryTool",
    "WorkIn",
]
