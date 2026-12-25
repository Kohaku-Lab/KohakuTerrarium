"""The tools of the keeper. They work on the creature its session belongs to."""

from typing import Any

from kohakuterrarium.errors import KTError
from kohakuterrarium.modules.tool.base import BaseTool, ToolContext, ToolResult
from kohakuterrarium.studio.raising.keeper.desk import DESK_KEY, KeeperDesk
from kohakuterrarium.studio.raising.keeper.offers import KINDS


class KeeperTool(BaseTool):
    """A tool that needs the desk of the keeper."""

    needs_context = True
    name = ""
    about = ""
    properties: dict[str, dict[str, Any]] = {}
    required: tuple[str, ...] = ()
    reads = False
    # What looks at the creature or runs it waits for the files written before it.
    is_concurrency_safe = False

    @property
    def tool_name(self) -> str:
        return self.name

    @property
    def description(self) -> str:
        return self.about

    def get_parameters_schema(self) -> dict[str, Any]:
        return {
            "type": "object",
            "properties": self.properties,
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


class LookAtCreature(KeeperTool):
    name = "look_at_creature"
    about = (
        "Show the files of the creature you raise, what it can do with them and what is "
        "wrong. Use it before the first change and after every one."
    )
    reads = True

    async def use(self, desk: KeeperDesk, args: dict[str, Any]) -> str:
        return await desk.look()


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

    async def use(self, desk: KeeperDesk, args: dict[str, Any]) -> ToolResult:
        message = str(args.get("message") or "").strip()
        if not message:
            return ToolResult(error="message is empty")
        return await desk.say(message, fresh=args.get("fresh") is True)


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
    runs_code = True

    async def use(self, desk: KeeperDesk, args: dict[str, Any]) -> ToolResult:
        given = args.get("args") or {}
        if not isinstance(given, dict):
            return ToolResult(error="args is an object")
        return await desk.use_tool(str(args.get("tool") or ""), given)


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

    async def use(self, desk: KeeperDesk, args: dict[str, Any]) -> str:
        return await desk.rename(
            str(args.get("name") or "").strip(),
            str(args.get("description") or "").strip(),
        )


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


__all__ = [
    "FindParts",
    "KeeperTool",
    "LookAtCreature",
    "NameCreature",
    "ReadGuide",
    "TryCreature",
    "TryTool",
    "WorkIn",
]
