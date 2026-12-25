"""What happens around a request to the keeper: the creature is kept as it was."""

from typing import Any

from kohakuterrarium.modules.plugin.base import BasePlugin, PluginContext
from kohakuterrarium.studio.raising.keeper.desk import DESK_KEY, KeeperDesk


class KeepsBefore(BasePlugin):
    """Before each request of the user, has the desk keep the files of the creature and
    tells the keeper what the user tried."""

    name = "keeps_before"
    description = "Keeps the creature as it was, so that a change can be taken back."

    async def on_load(self, context: PluginContext) -> None:
        self._context = context

    def _desk(self) -> KeeperDesk | None:
        agent = self._context.host_agent
        environment = agent.environment if agent is not None else None
        return environment.get(DESK_KEY) if environment is not None else None

    async def on_event(self, event: Any) -> None:
        if event.type == "user_input" and (desk := self._desk()) is not None:
            await desk.keep()
            if tried := await desk.tried():
                agent = self._context.host_agent
                agent.add_slip(tried, source=self.name, key="tried")

    async def on_turn_end(self, event: Any, interrupted: bool) -> None:
        if (desk := self._desk()) is not None:
            await desk.note_made()
