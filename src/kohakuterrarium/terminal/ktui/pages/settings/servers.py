"""The MCP servers of a creature on the Settings page: a row for each, adding one, for whom
it is, and taking it away. Works on a local engine and on a session in a server alike.
"""

from collections.abc import Awaitable
from typing import TYPE_CHECKING, Any

from kohakutui.ui import Picker

from kohakuterrarium.studio.sessions.creature.servers import FOR_WHOM, ServersOf
from kohakuterrarium.terminal.ktui.format import one_line
from kohakuterrarium.terminal.ktui.pages.settings.rows import Row
from kohakuterrarium.terminal.ktui.words import many, reason_of, said_by_server, say
from kohakuterrarium.terrarium.service.service import LocalTerrariumService

if TYPE_CHECKING:
    from kohakuterrarium.terminal.ktui.pages.settings.modules import Modules
    from kohakuterrarium.terminal.ktui.shell.shell import Entry

SERVER = "mcp"
# the row that gives this creature a server
ADD_SERVER = "server:"
_WHOSE = {
    "everyone": "for every creature",
    "project": "this project",
    "config": "from its config",
    "session": "this conversation",
    "creature": "only this one",
}
_FOR = {
    "creature": "Only this creature, in this conversation",
    "session": "Every creature in this conversation",
    "project": "Every conversation of this project",
    "everyone": "Every creature",
}


def row_of(module: dict) -> Row:
    """An MCP server: whence it is, and how it stands."""
    said = [say(_WHOSE.get(module["source"], module["source"]))]
    match module["status"]:
        case "connected":
            count = len(module["tools"])
            said.append(many(count, "{n} tool", "{n} tools"))
        case "connecting":
            said.append(say("connecting…"))
        case "waiting":
            said.append(say("connects with the next message"))
        case "failed":
            said.append(one_line(said_by_server(module["error"]), 200))
    movable = module["source"] in FOR_WHOM
    return Row(
        label=module["name"],
        detail=" · ".join(said),
        action=f"module:{SERVER}:{module['name']}",
        enter="actions" if movable or module["status"] == "failed" else "",
        on=module["enabled"],
    )


class Servers:
    """What is done with the servers of the creatures whose ``modules`` are shown."""

    def __init__(self, modules: "Modules") -> None:
        self._modules = modules
        self._shell = modules.shell

    def _of(self, entry: "Entry") -> Any:
        engine, cid = self._shell.engine, entry.creature.creature_id
        if (remote := getattr(engine, "remote_service", None)) is not None:
            return remote.servers_of(cid)
        return ServersOf(LocalTerrariumService(engine), cid)

    async def menu(self, entry: "Entry", name: str) -> None:
        """What can be done with a server beside its switch."""
        module = self._modules.find(entry.creature.creature_id, f"{SERVER}:{name}")
        if module is None:
            return
        source, servers = module["source"], self._of(entry)
        actions = []
        if module["status"] == "failed":
            actions.append({"label": say("try it again"), "value": "again"})
        if source in FOR_WHOM:
            actions.append({"label": say("for whom it is…"), "value": "whose"})
        if source in ("creature", "session"):
            actions.append({"label": say("remove"), "value": "remove"})
        title = say("MCP server {name}", name=name)
        match await self._shell.panel(Picker(items=actions, title=title)):
            case "again":
                await self._change(entry, self._modules.again(entry, name))
            case "whose":
                to = await self._for_whom(servers, title)
                if to and to != source:
                    await self._change(entry, servers.move(name, source, to))
            case "remove":
                await self._change(entry, servers.take(name, source))

    async def add(self, entry: "Entry") -> None:
        """Give the servers of a pasted text to this creature, or to more of them."""
        if not (added := await self._shell.config_edit.pasted_servers()):
            return
        servers, title = self._of(entry), say("For whom?")
        if not (to := await self._for_whom(servers, title)):
            return
        if await self._change(entry, servers.put(added, to)):
            names = ", ".join(one["name"] for one in added)
            said = say("{names} added", names=names)
            self._shell.app.notify(f"{said} · {say(_WHOSE[to])}", "success")

    async def _for_whom(self, servers: Any, title: str) -> str | None:
        try:
            choices = (await servers.choices())["for_whom"]
        except Exception as exc:
            self._shell.app.notify(one_line(reason_of(exc), 300), "error")
            return None
        items = [{"label": say(_FOR[one]), "value": one} for one in choices]
        return await self._shell.panel(Picker(items=items, title=title))

    async def _change(self, entry: "Entry", change: Awaitable[Any]) -> bool:
        """Do it and read the modules again; False when it was refused, which is told."""
        try:
            await change
        except Exception as exc:
            self._shell.app.notify(one_line(reason_of(exc), 300), "error")
            return False
        await self._modules.load(entry.creature.creature_id)
        return True


__all__ = ["ADD_SERVER", "SERVER", "Servers", "row_of"]
