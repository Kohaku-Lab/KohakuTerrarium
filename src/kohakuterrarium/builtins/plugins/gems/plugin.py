"""``gems``: gives a creature the tools and the words of a Gem.

The host of the Gems puts a desk into the environment of the Gem's graph. A creature
without one, in ``kt run`` or by a user's click, has no tool and no text of it.
"""

from typing import Any

from kohakuterrarium.builtins.plugins.gems.specs import TOOL_NAMES, TOOL_SPECS, TOPICS
from kohakuterrarium.builtins.plugins.gems.tool import GemTool
from kohakuterrarium.builtins.tools.info import InfoTool
from kohakuterrarium.core.events import EventType
from kohakuterrarium.core.incoming.ways import way_said
from kohakuterrarium.modules.plugin.base import (
    BasePlugin,
    PluginContext,
    ToolVisibility,
)
from kohakuterrarium.modules.tool.base import BaseTool
from kohakuterrarium.utils.tool_names import current_tool_name

DESK_KEY = "gems.desk"
# The topic about the chat places, which differ from Gems to Gems.
WAYS = "ways"
# A Gem wakes by its own clock, and works on whole sessions where these tools work
# on one graph.
REPLACED_TOOLS = frozenset(
    {
        "wake_later",
        "send_channel",
        "group_send",
        "group_status",
        "group_add_node",
        "group_remove_node",
        "group_control_node",
        "group_channel",
        "group_wire",
    }
)


class GemsPlugin(BasePlugin):
    """The side of a Gem that is inside its creature."""

    name = "gems"
    listed = False
    description = "The tools of a Gems, which has them by itself. In another creature it does nothing."
    priority = 40
    doc_prefix = "gems"

    def __init__(self, **_options: Any) -> None:
        super().__init__()
        self._context: PluginContext | None = None
        self._tools = [GemTool(self, spec) for spec in TOOL_SPECS]
        # For a creature that has none; it reads the topics of this plugin.
        self._info = InfoTool()
        # What it was told last of the session the user looked at.
        self._seen = ""

    async def on_load(self, context: PluginContext) -> None:
        self._context = context

    def desk(self, context: PluginContext | None = None) -> Any:
        """The desk of the Gem this creature is, or ``None``."""
        agent = getattr(context or self._context, "host_agent", None)
        environment = getattr(agent, "environment", None)
        desk = environment.get(DESK_KEY) if environment is not None else None
        return desk if desk is not None and desk.belongs_to(agent) else None

    def contribute_tools(self) -> list[BaseTool]:
        return [*self._tools, self._info]

    def get_prompt_content(self, context: PluginContext) -> str | None:
        desk = self.desk(context)
        return desk.prompt() if desk is not None else None

    def get_tool_visibility(self, context: PluginContext) -> ToolVisibility | None:
        if self.desk(context) is not None:
            return ToolVisibility(hidden_tools=REPLACED_TOOLS)
        registry = getattr(context.host_agent, "registry", None)
        brought = registry is not None and registry.get_tool("info") is self._info
        return ToolVisibility(
            hidden_tools=TOOL_NAMES | {"info"} if brought else TOOL_NAMES
        )

    async def on_event(self, event: Any) -> None:
        """Words of the user show that they know its results so far. Those from the page
        come with the session they looked at last, when that is news."""
        if event.type != EventType.USER_INPUT or (desk := self.desk()) is None:
            return
        desk.user_writes()
        if way_said(event) not in ("", "page", "phone"):
            return
        seen = await desk.looked_at()
        if seen and seen != self._seen:
            self._context.add_slip(seen, key="seen")
        self._seen = seen

    async def on_turn_end(self, event: Any, interrupted: bool) -> None:
        if (desk := self.desk()) is not None:
            await desk.turn_ends()

    async def pre_tool_execute(self, args: dict, **kwargs: Any) -> dict | None:
        """A Gem never waits for an answer: what it asks comes back as a message."""
        name = current_tool_name(str(kwargs.get("tool_name") or ""))
        if name != "ask" or not args.get("wait") or self.desk() is None:
            return None
        return {**args, "wait": False}

    async def post_tool_execute(self, result: Any, **kwargs: Any) -> None:
        """What a Gem asks reaches its user the way its results do."""
        name = current_tool_name(str(kwargs.get("tool_name") or ""))
        question = (getattr(result, "metadata", None) or {}).get("question")
        if name == "ask" and question and (desk := self.desk()) is not None:
            desk.ask(**question)

    def doc_topics(self, context: PluginContext | None) -> list[str]:
        return [*TOPICS, WAYS] if self.desk(context) is not None else []

    def doc_topic(self, topic: str, context: PluginContext | None) -> str | None:
        desk = self.desk(context)
        if desk is None:
            return None
        return desk.ways() if topic == WAYS else TOPICS.get(topic)


__all__ = ["DESK_KEY", "REPLACED_TOOLS", "GemsPlugin"]
