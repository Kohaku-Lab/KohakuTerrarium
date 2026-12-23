"""The ``/computer`` user command: the desktops that are kept, and starting over."""

import asyncio
from typing import Any

from kohakuterrarium.computer.errors import ComputerError
from kohakuterrarium.computer.places.protocol import DeskInfo, Place
from kohakuterrarium.modules.user_command.base import (
    BaseUserCommand,
    CommandLayer,
    UserCommandContext,
    UserCommandResult,
)

USAGE = (
    "Usage: /computer [list] shows the desktops that are kept, /computer reset "
    "starts this creature's desktop over, /computer delete <id> removes one"
)


class ComputerCommand(BaseUserCommand):
    """List, reset and delete the desktops creatures work at."""

    name = "computer"
    aliases: list[str] = []
    description = "Desktops of the creatures: list, reset, delete <id>"
    layer = CommandLayer.AGENT
    override = False

    def __init__(self, plugin: Any) -> None:
        super().__init__()
        self._plugin = plugin

    async def _execute(
        self, args: str, context: UserCommandContext
    ) -> UserCommandResult:
        word, _, rest = (args or "").strip().partition(" ")
        try:
            match word.lower(), rest.strip():
                case ("" | "list" | "status"), "":
                    return UserCommandResult(output=await self._list())
                case "reset", place:
                    await self._plugin.session(place).start_over()
                    return UserCommandResult(
                        output="The next use starts a new desktop."
                    )
                case "delete", desk_id if desk_id:
                    return await self._delete(desk_id)
        except ComputerError as exc:
            return UserCommandResult(error=str(exc))
        return UserCommandResult(error=USAGE)

    async def _list(self) -> str:
        found = await kept_desks(self._plugin.known().values())
        if not found:
            return "No desktop is kept."
        return "\n".join(
            f"{desk.id}  {desk.creature}  {'running' if desk.running else 'stopped'}"
            f"  {_megabytes(desk)}  session {desk.session}"
            for desk in found
        )

    async def _delete(self, desk_id: str) -> UserCommandResult:
        places = self._plugin.known()
        for desk in await kept_desks(places.values(), sizes=False):
            if desk.id == desk_id:
                await places[desk.place].remove(desk_id)
                return UserCommandResult(output=f"{desk_id} is deleted.")
        return UserCommandResult(error=f"There is no desktop {desk_id!r}.")


async def kept_desks(places: Any, sizes: bool = True) -> list[DeskInfo]:
    """The desks of every place that can be asked now."""

    async def ask(place: Place) -> list[DeskInfo]:
        try:
            return await place.desks(sizes=sizes)
        except ComputerError:
            return []

    return [desk for some in await asyncio.gather(*map(ask, places)) for desk in some]


def _megabytes(desk: DeskInfo) -> str:
    if desk.size_bytes is None:
        return "size unknown"
    return f"{desk.size_bytes / 1e6:.0f} MB"
