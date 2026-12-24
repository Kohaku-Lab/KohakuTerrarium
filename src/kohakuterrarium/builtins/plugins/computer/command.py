"""The ``/computer`` user command: the desktops that are kept, and starting over."""

from typing import Any

from kohakuterrarium.builtins.command_words import Say
from kohakuterrarium.computer.errors import ComputerError
from kohakuterrarium.computer.places.protocol import DeskInfo
from kohakuterrarium.modules.user_command.base import (
    BaseUserCommand,
    CommandLayer,
    UserCommandContext,
    UserCommandResult,
)
from kohakuterrarium.utils.deferred import deferred

kept_desks = deferred("kohakuterrarium.computer.desks:kept_desks")
remove_desk = deferred("kohakuterrarium.computer.desks:remove_desk")

USAGE = (
    "/computer [list] shows the desktops that are kept, /computer reset "
    "starts this creature's desktop over, /computer delete <id> removes one"
)


KEPT_BY_USER = (
    "This desktop is yours and is not started over; sign it out in the settings, under "
    "computer use."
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
        say = Say.to(context)
        word, _, rest = (args or "").strip().partition(" ")
        try:
            match word.lower(), rest.strip():
                case ("" | "list" | "status"), "":
                    return UserCommandResult(output=await self._list(say))
                case "reset", place:
                    session = self._plugin.session(place)
                    if not session.place.features.resets:
                        return UserCommandResult(error=say(KEPT_BY_USER))
                    await session.start_over()
                    return UserCommandResult(
                        output=say("The next use starts a new desktop.")
                    )
                case "delete", desk_id if desk_id:
                    return await self._delete(say, desk_id)
        except ComputerError as exc:
            return UserCommandResult(error=str(exc))
        return UserCommandResult(error=say("Usage: {line}", line=say(USAGE)))

    async def _list(self, say: Say) -> str:
        found = await kept_desks(self._plugin.known().values())
        if not found:
            return say("No desktop is kept.")
        return "\n".join(
            f"{desk.id}  {desk.creature}  {say('running' if desk.running else 'stopped')}"
            f"  {_megabytes(say, desk)}  " + say("session {id}", id=desk.session)
            for desk in found
        )

    async def _delete(self, say: Say, desk_id: str) -> UserCommandResult:
        places = self._plugin.known()
        for desk in await kept_desks(places.values(), sizes=False):
            if desk.id == desk_id:
                await remove_desk(places[desk.place], desk_id)
                return UserCommandResult(output=say("{name} is deleted.", name=desk_id))
        return UserCommandResult(
            error=say("There is no desktop {name!r}.", name=desk_id)
        )


def _megabytes(say: Say, desk: DeskInfo) -> str:
    if desk.size_bytes is None:
        return say("size unknown")
    return f"{desk.size_bytes / 1e6:.0f} MB"
