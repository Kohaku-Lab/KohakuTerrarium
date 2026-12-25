"""The door for other machines: opened and closed while the server runs."""

import asyncio
import errno
from collections.abc import Callable
from contextlib import suppress
from dataclasses import replace
from pathlib import Path
from typing import Any, Literal

from kohakuterrarium.api.auth.accounts.first_admin import COMMAND
from kohakuterrarium.api.auth.nodes.scopes import AccountShutError
from kohakuterrarium.api.auth.nodes.worker_tokens import (
    NoOwnerError,
    UnknownTokenError,
    WorkerTokens,
)
from kohakuterrarium.api.deps import awake_services, node_of
from kohakuterrarium.api.machines.choice import HERE, HOME, Choice, ChoiceFile
from kohakuterrarium.api.machines.former_address import FormerAddress
from kohakuterrarium.laboratory._internal.door import Door
from kohakuterrarium.laboratory._internal.handshake import NotYetError
from kohakuterrarium.laboratory._internal.host import HostEngine
from kohakuterrarium.laboratory.host_token import load_or_make_host_token
from kohakuterrarium.terrarium.multi_node.record import record_of
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.network import host_api
from kohakuterrarium.utils.network.lan_address import is_own_address, lan_address

WebSocketTransport = deferred(
    "kohakuterrarium.laboratory._internal.transport.ws:WebSocketTransport"
)

logger = get_logger(__name__)

LOOK_SECONDS = 30
LOOPBACK = "127.0.0.1"
WILDCARDS = ("", "0.0.0.0", "::")

State = Literal["closed", "open", "waiting"]

# What the system says about an address it does not give, by the reason the page knows.
_REASONS = {
    "port_in_use": {errno.EADDRINUSE, 10048},
    "address_not_here": {errno.EADDRNOTAVAIL, 10049},
    "port_refused": {errno.EACCES, errno.EPERM, 10013},
}


class JoiningError(Exception):
    """Why the switch cannot do what was asked; ``reason`` is a word the page knows."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


class Joining:
    """Whether other machines may join this server, where, and what is in the way.

    A server started with ``--mode lab-host`` is open where its options say, and the
    choice of the user does not count until it is started without.
    ``app_state.lab_mode`` and ``lab_bind`` follow what holds now.
    """

    def __init__(
        self,
        app_state: Any,
        path: Path,
        *,
        find_address: Callable[[], str | None] = lan_address,
        is_here: Callable[[str], bool] = is_own_address,
        look_seconds: float = LOOK_SECONDS,
    ) -> None:
        self.given = app_state.lab_mode == "lab-host"
        self.state: State = "closed"
        self.reason = ""
        self.detail = ""
        # Rises with every change of what :meth:`overview` tells.
        self.version = 0
        self._app = app_state
        self._file = ChoiceFile(path)
        self._former = FormerAddress(path.with_name(f"{path.stem}_address.json"))
        self._choice = Choice()
        self._find_address = find_address
        self._is_here = is_here
        self._look_seconds = look_seconds
        self._bound: tuple[str, int] | None = None
        self._changing = asyncio.Lock()
        self._watching: asyncio.Task[None] | None = None

    async def start(self) -> None:
        """Open what the start command says, which may raise, or what was open last."""
        await asyncio.to_thread(self._former.read)
        if self.given:
            await self._listen(*parse_bind(self._app.lab_bind))
        else:
            self._choice = await asyncio.to_thread(self._file.read)
            if self._choice.on:
                async with self._changing:
                    await self._follow()
        await self._note_address()
        self._watching = asyncio.create_task(self._watch())

    async def stop(self) -> None:
        """Close with the server; the choice stays."""
        if self._watching is not None:
            self._watching.cancel()
            with suppress(asyncio.CancelledError):
                await self._watching
        async with self._changing:
            await self._shut()

    async def change(self, **values: Any) -> None:
        """Take over some values of the :class:`Choice` and act on them at once.

        An address that cannot be opened now is told by :meth:`overview` and tried
        again. Raises :class:`JoiningError` for what makes no sense, and ``OSError``
        when the choice cannot be saved.
        """
        if self.given:
            raise JoiningError("given_at_start")
        async with self._changing:
            choice = replace(self._choice, **values)
            if not choice.makes_sense:
                raise JoiningError("address_wrong")
            await asyncio.to_thread(self._file.write, choice)
            self._choice = choice
            await self._follow()
            await self._note_address()

    @property
    def address(self) -> str | None:
        """Where other machines join, None while they cannot."""
        if self._bound is None:
            return None
        if self._choice.is_url and not self.given:
            return self._choice.address
        host, port = self._bound
        if self._choice.address and not self._choice.ip and not self.given:
            host = self._choice.address
        elif self._choice.ip and self._choice.place == HERE and not self.given:
            host = self._choice.ip
        elif host in WILDCARDS:
            host = self._find_address() or LOOPBACK
        return f"ws://{_in_url(host)}:{port}"

    @property
    def reaches_out(self) -> bool:
        """Whether it listens where other computers can come."""
        return self._bound is not None and not host_api.is_loopback(self._bound[0])

    def overview(self) -> dict[str, Any]:
        """What the page shows; without the token."""
        machines, creatures = self._at_work()
        return {
            "state": self.state,
            "given": self.given,
            "address": self.address,
            "reason": self.reason,
            "detail": self.detail,
            "place": self._choice.place,
            "port": self._choice.port,
            "own_address": self._choice.address,
            "home_address": self._find_address(),
            "former_addresses": self._former.told(),
            "machines": machines,
            "creatures": creatures,
        }

    def _at_work(self) -> tuple[int, int]:
        """How many machines of all accounts are connected, and the creatures there."""
        machines = creatures = 0
        for service in awake_services(self._app):
            host = getattr(service, "host", None)
            names = host.alive_clients() if host is not None else ()
            known = record_of(service).creatures
            machines += len(names)
            creatures += sum(len(known.get(name, ())) for name in names)
        return machines, creatures

    async def _watch(self) -> None:
        """Try again what did not open, and leave an address this computer lost.

        One given at the start stays open where it is; only what it is called is noted.
        """
        while True:
            await asyncio.sleep(self._look_seconds)
            async with self._changing:
                try:
                    if not self.given and (self.state == "waiting" or self._is_lost()):
                        await self._follow(anew=True)
                    await self._note_address()
                except Exception:
                    logger.exception("The address for machines was not looked at")

    async def _note_address(self) -> None:
        # Open everywhere while there is no network: nobody joins at the loopback.
        if self._bound and self._bound[0] in WILDCARDS and not self._find_address():
            return
        if await asyncio.to_thread(self._former.note, self.address):
            self.version += 1

    def _is_lost(self) -> bool:
        if self._bound is None or self._bound[0] in WILDCARDS:
            return False
        return not self._is_here(self._bound[0])

    async def _follow(self, *, anew: bool = False) -> None:
        """Make the door what the choice says; one that is right already stays."""
        before = (self.state, self.reason, self.detail, self.address)
        choice = self._choice
        if not choice.on:
            await self._shut()
            self._app.lab_mode = "standalone"
            self._tell("closed")
        else:
            self._app.lab_mode = "lab-host"
            await self._take_token()
            try:
                host = self._host(choice)
                if anew or self._bound != (host, choice.port):
                    await self._shut()
                    await self._listen(host, choice.port)
                self._tell("open")
            except JoiningError as exc:
                await self._shut()
                self._tell("waiting", exc.reason)
            except (OSError, ValueError, OverflowError) as exc:
                await self._shut()
                self._tell("waiting", _reason_of(exc), str(exc))
        now = (self.state, self.reason, self.detail, self.address)
        if now != before or not anew:
            self.version += 1
            logger.info("machines may join", state=self.state, reason=self.reason)

    def _tell(self, state: State, reason: str = "", detail: str = "") -> None:
        self.state, self.reason, self.detail = state, reason, detail

    def _host(self, choice: Choice) -> str:
        """Where to listen; raises :class:`JoiningError` when there is no such place."""
        if choice.place == HERE:
            return LOOPBACK
        if choice.ip:
            if choice.ip not in WILDCARDS and not self._is_here(choice.ip):
                raise JoiningError("address_not_here")
            return choice.ip
        found = self._find_address()
        if found is None:
            raise JoiningError("no_network")
        return found

    async def _take_token(self) -> None:
        if not self._app.lab_token:
            self._app.lab_token = await asyncio.to_thread(load_or_make_host_token)
            self._app.lab_token_made = True

    async def _listen(self, host: str, port: int) -> None:
        tokens = WorkerTokens(self._app)

        async def host_of(token: str) -> HostEngine | None:
            try:
                user = await asyncio.to_thread(tokens.account_of, token)
            except NoOwnerError:
                raise NotYetError(f"no administrator yet: {COMMAND}") from None
            except UnknownTokenError:
                return None
            try:
                node = await asyncio.to_thread(node_of, self._app, user)
            except AccountShutError:
                return None
            return await node.open()

        door = Door(WebSocketTransport(), host_of)
        await door.open(_in_url(host), port)
        self._app.lab_door = door
        if not self.given:
            self._app.lab_bind = f"{_in_url(host)}:{port}"
        # Port 0 took a free one.
        self._bound = (host.strip("[]"), port or door.server.local_addr[1])
        self._tell("open")
        host_api.announce(self._bound[1], host_api.LAB)

    async def _shut(self) -> None:
        door, self._app.lab_door = self._app.lab_door, None
        bound, self._bound = self._bound, None
        if bound is not None:
            host_api.withdraw(bound[1])
        if door is not None:
            await door.close()


def parse_bind(bind: str) -> tuple[str, int]:
    """Parse ``host:port`` into a tuple; ``port == 0`` selects ephemeral."""
    if ":" not in bind:
        raise ValueError(f"invalid lab bind {bind!r}; expected host:port")
    host, _, port_str = bind.rpartition(":")
    return host, int(port_str)


def _in_url(host: str) -> str:
    return f"[{host}]" if ":" in host and not host.startswith("[") else host


def _reason_of(exc: Exception) -> str:
    """The word for an address that did not open."""
    if not isinstance(exc, OSError):
        return "failed"
    # Newer versions of asyncio give no number for an address that is not here.
    number = exc.errno or errno.EADDRNOTAVAIL
    return next((word for word, all in _REASONS.items() if number in all), "failed")


__all__ = ["HERE", "HOME", "Joining", "JoiningError", "parse_bind"]
