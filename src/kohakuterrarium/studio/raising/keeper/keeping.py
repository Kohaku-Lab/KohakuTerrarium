"""What happens around a request to the keeper: the creature is kept as it was."""

import re
from typing import Any

from kohakuterrarium.modules.plugin.base import (
    BasePlugin,
    PluginContext,
    ToolVisibility,
)
from kohakuterrarium.studio.raising.keeper.desk import DESK_KEY, KeeperDesk

_LANGUAGE = (
    "[Write every sentence in the language of the user, as in: {quote}\n"
    "Also one between two tool calls, the line about the creature, and the description "
    "of a tool you write for it.{called}]"
)
# What the page calls a creature, by the script of who writes.
_CALLED = (
    (re.compile("[\u3040-\u30ff]"), "クリーチャー"),
    (re.compile("[\uac00-\ud7af]"), "크리처"),
    (re.compile("[\u4e00-\u9fff]"), "生物"),
)
_CALL_IT = " (A creature is {word} on the page.)"
_OPENED = '[The user has this open on the page: {what}. "This" or "it" may mean it.]'
_QUOTED_CHARS = 80
_FOR_TEAMS = ToolVisibility(hidden_tools=frozenset({"add_creature", "remove_creature"}))


def _called(text: str) -> str:
    word = next((word for script, word in _CALLED if script.search(text)), "")
    return _CALL_IT.format(word=word) if word else ""


class KeepsBefore(BasePlugin):
    """Before each request of the user, has the desk keep the files of the creature,
    and tells the keeper what the user tried and which language they write."""

    name = "keeps_before"
    description = "Keeps the creature as it was, so that a change can be taken back."

    # None until the plugin is loaded, which is after the tools were first asked for.
    _context: PluginContext | None = None

    async def on_load(self, context: PluginContext) -> None:
        self._context = context

    def _desk(self) -> KeeperDesk | None:
        agent = self._context.host_agent if self._context is not None else None
        environment = agent.environment if agent is not None else None
        return environment.get(DESK_KEY) if environment is not None else None

    def get_tool_visibility(self, context: PluginContext) -> ToolVisibility | None:
        desk = self._desk()
        return None if desk is not None and desk.may_have_teams else _FOR_TEAMS

    async def on_event(self, event: Any) -> None:
        if event.type == "user_input" and (desk := self._desk()) is not None:
            agent = self._context.host_agent
            if told := await desk.went_back():
                agent.add_slip(told, source=self.name, key="went_back")
            await desk.keep(event.get_text_content())
            if quote := " ".join(event.get_text_content().split())[:_QUOTED_CHARS]:
                told = _LANGUAGE.format(quote=quote, called=_called(quote))
                agent.add_slip(told, source=self.name, key="language")
            if opened := await desk.opened():
                told = _OPENED.format(what=opened)
                agent.add_slip(told, source=self.name, key="opened")
            if tried := await desk.tried():
                agent.add_slip(tried, source=self.name, key="tried")

    async def on_turn_end(self, event: Any, interrupted: bool) -> None:
        if (desk := self._desk()) is not None:
            await desk.note_made()
