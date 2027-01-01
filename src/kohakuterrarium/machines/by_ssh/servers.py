"""Every server of this KT that is a machine by SSH."""

import asyncio
import ipaddress
import secrets
from collections.abc import Callable
from contextlib import suppress
from pathlib import Path
from typing import TYPE_CHECKING, Any

from kohakuterrarium.errors import KTError
from kohakuterrarium.hypha.place import SSH, parse_place
from kohakuterrarium.machines.by_ssh.errors import ServerError, UnknownServerError
from kohakuterrarium.machines.by_ssh.holding import Holding
from kohakuterrarium.machines.by_ssh.record import Server, ServerFile
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.logging import get_logger

if TYPE_CHECKING:
    from kohakuterrarium.machines.by_ssh.server import Desk, KeptServer

# A KT without such servers does not load what reaches them.
keep = deferred("kohakuterrarium.machines.by_ssh.server:KeptServer")

logger = get_logger(__name__)

_REMOVED_KEPT = 100
_OWN_FOLDER = "kohakuterrarium"


class SshServers:
    """Keeps a line to each. Of several KTs with one config folder only one does.

    ``any_known`` hears whether there are servers at all, whenever that may be new.
    """

    def __init__(
        self,
        desk: "Desk",
        *,
        any_known: Callable[[bool], None] = lambda _any: None,
        path: Path | None = None,
    ) -> None:
        self._desk, self._any_known = desk, any_known
        self._file = ServerFile(path)
        claim = self._file.path.with_name("ssh-machines-kept.json")
        self._holding = Holding(claim, self._take_up, self._let_go)
        self._kept: dict[str, "KeptServer"] = {}
        # Those that were removed here, each login once.
        self._removed: list[Server] = []
        # Whether the file is still to be read, and is not written until then.
        self._unread = False
        self._ending: set[asyncio.Task] = set()
        # Rises with every change of what :meth:`overview` tells.
        self.version = 0

    async def start(self) -> None:
        """Reach the servers that are known."""
        try:
            any_there = bool((await asyncio.to_thread(self._file.read))[0])
        except OSError:
            any_there = True
        if any_there:
            self._holding.begin()

    async def stop(self) -> None:
        """Let every line go; what runs at the servers goes on."""
        await self._holding.end()
        await self._let_go()

    async def _take_up(self) -> None:
        self._unread = True
        try:
            await self._read()
        except OSError as error:
            logger.warning("the list of servers cannot be read", error=str(error))

    async def _read(self) -> None:
        """Keep the servers of the file, unless that was done; raises ``OSError``."""
        if not self._unread:
            return
        servers, self._removed = await asyncio.to_thread(self._file.read)
        self._unread = False
        for server in servers:
            if server.id not in self._kept:
                self._keep(server)
        self._any_known(bool(self._kept))

    async def _let_go(self) -> None:
        kept, self._kept = self._kept, {}
        await asyncio.gather(*(one.stop() for one in kept.values()))
        self._any_known(False)
        self.told()

    def overview(self) -> list[dict[str, Any]]:
        """How each server stands."""
        return [one.to_dict() for one in self._kept.values()]

    async def add(
        self, text: str, *, folder: str = "", account: int | None = None
    ) -> str:
        """Make the server behind a login a machine; its id. :meth:`overview` tells how it
        goes. Raises :class:`ServerError`, or ``PlaceTextError`` for a text that is none.
        """
        place = parse_place(text)
        if place.kind != SSH:
            raise ServerError("not_ssh")
        folder = folder.strip() or place.folder
        if folder:
            folder = parse_place(f"x:{folder}").folder or "~"
            if folder.rpartition("/")[2] != _OWN_FOLDER:
                folder = f"{folder.rstrip('/')}/{_OWN_FOLDER}"
        if not await self._holding.asked():
            raise ServerError("kept_elsewhere")
        try:
            await self._read()
        except OSError as error:
            raise ServerError("list_unread", str(error)) from error
        login = place.base
        for one in self._kept.values():
            if _same(one.server, login, account):
                await one.use_folder(folder)
                await one.want_back()
                return one.server.id
        was = next((o for o in self._removed if _same(o, login, account)), None)
        server = Server(
            id=secrets.token_hex(6),
            text=login,
            name=was.name if was else _name_of(place.target),
            folder=folder,
            account=account,
            before=was.pairing if was else "",
        )
        if was is not None:
            # It may have been removed after the user had disconnected it.
            with suppress(KTError):
                await self._desk.let_back(server)
        self._keep(server)
        await self._save()
        self._any_known(True)
        return server.id

    def again(self, server_id: str) -> None:
        """Try to reach a server now."""
        self._one(server_id).again()

    async def know_host(self, server_id: str, key: str) -> None:
        """Accept the key of a server that the user has seen."""
        await self._one(server_id).know_host(key)

    async def remove(
        self, server_id: str, *, there: bool, anyway: bool = False
    ) -> dict[str, Any]:
        """Keep a server no more: its worker ends, and with ``there`` what KT put there is
        deleted. Its ``pairing`` is still to be ended here; see
        :meth:`KeptServer.take_away` for the rest.

        Raises :class:`ServerError` and deletes nothing when what was written there did not
        come over first, unless ``anyway``.
        """
        one = self._one(server_id)
        if there and not anyway and not await one.bring_over():
            raise ServerError("not_brought", name=one.server.name)
        done = await one.take_away(there=there)
        await self._drop(server_id)
        return {**done, "pairing": one.server.pairing, "text": one.server.text}

    def id_of(self, named: str) -> str:
        """The id of the server with this id, name or login."""
        for one in self._kept.values():
            if named in (one.server.id, one.server.name, one.server.text):
                return one.server.id
        raise UnknownServerError(named)

    def _one(self, server_id: str) -> "KeptServer":
        if (one := self._kept.get(server_id)) is None:
            raise UnknownServerError(server_id)
        return one

    def _keep(self, server: Server) -> None:
        self._kept[server.id] = one = keep(server, self._desk, self)
        one.start()
        self.told()

    async def _drop(self, server_id: str) -> None:
        if (one := self._kept.pop(server_id, None)) is not None:
            await one.stop()
            self._note_removed(one.server)
            await self._save()
        if not self._kept:
            await self._holding.end()
        self._any_known(bool(self._kept))
        self.told()

    async def _save(self) -> None:
        await self._read()
        rows = [one.server for one in self._kept.values()]
        await asyncio.to_thread(self._file.write, rows, list(self._removed))

    def _note_removed(self, server: Server) -> None:
        if server.pairing:
            others = (server.text, server.account)
            kept = [one for one in self._removed if not _same(one, *others)]
            self._removed = [*kept, server][-_REMOVED_KEPT:]

    # What a server tells

    def told(self) -> None:
        self.version += 1

    def changed(self, server: Server) -> None:
        self.told()
        self._soon(self._save())

    def is_claimed(self, pairing: str, by_other_than: str) -> str:
        if not pairing:
            return ""
        others = (one.server for one in self._kept.values())
        found = (o for o in others if o.pairing == pairing and o.id != by_other_than)
        return next((one.name for one in found), "")

    def removed(self, server: Server) -> None:
        logger.info("a server is no machine any more", client_name=server.name)
        self._soon(self._drop(server.id))

    def _soon(self, work: Any) -> None:
        task = asyncio.create_task(work)
        self._ending.add(task)
        task.add_done_callback(self._ending.discard)


def _same(server: Server, login: str, account: int | None) -> bool:
    return (server.text, server.account) == (login, account)


def _name_of(target: str) -> str:
    """What to call the server of a login: the first word of its name."""
    host = target.rpartition("@")[2]
    host = host.partition("]")[0].strip("[") if host[:1] == "[" else host
    host = host if host.count(":") > 1 else host.partition(":")[0]
    try:
        ipaddress.ip_address(host)
    except ValueError:
        return host.split(".")[0]
    return host


__all__ = ["SshServers"]
