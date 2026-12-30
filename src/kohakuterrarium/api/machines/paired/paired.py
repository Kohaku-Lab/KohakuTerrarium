"""The paired machines of one server: let in by their key, and out at once when removed."""

import asyncio
from contextlib import suppress
from dataclasses import replace
from pathlib import Path
from typing import TYPE_CHECKING, Any

from kohakuterrarium.api._io_executor import run_in_io_executor
from kohakuterrarium.api.deps import awake_services
from kohakuterrarium.api.machines.hosts import Hosts
from kohakuterrarium.api.machines.paired.store import Machine, MachineStore
from kohakuterrarium.api.remote_access.shared_file import SharedFile
from kohakuterrarium.laboratory._internal.control import ControlError
from kohakuterrarium.laboratory._internal.envelope import EnvelopeDecodeError
from kohakuterrarium.laboratory._internal.handshake import (
    NotYetError,
    put_off,
    refuse_removed,
    say_ended,
)
from kohakuterrarium.laboratory._internal.host import HostEngine
from kohakuterrarium.laboratory._internal.proof import ask_proof
from kohakuterrarium.laboratory._internal.protocol import HelloPayload
from kohakuterrarium.laboratory._internal.transport.base import ConnectionClosed
from kohakuterrarium.laboratory.pairing.earlier import Earlier
from kohakuterrarium.laboratory.pairing.keys import kept_key, public_of
from kohakuterrarium.utils.logging import get_logger

if TYPE_CHECKING:
    from kohakuterrarium.api.remote_access.machines.line import LineConnection

logger = get_logger(__name__)

# How long a machine may take to prove itself.
PROOF_SECONDS = 10.0
# How soon a machine that another server has removed loses its connection here.
LOOK_SECONDS = 3.0


class PairedMachines:
    """Knows the machines with a key of their own and brings each to its account."""

    def __init__(self, app_state: Any, folder: Path) -> None:
        self._hosts = Hosts(app_state)
        self.store = MachineStore(
            folder / "machines.json", main_account=self._hosts.main_account
        )
        self._key_file = folder / "host-key"
        self._key = ""
        self._reading_key = asyncio.Lock()
        self._app = app_state
        self._looking: asyncio.Task[None] | None = None

    async def host_key(self) -> str:
        """The private key by which machines know this KT, made at the first use."""
        async with self._reading_key:
            self._key = self._key or await asyncio.to_thread(self._read_key)
        return self._key

    def _read_key(self) -> str:
        # Another server of the folder may need it for the first time as well.
        with SharedFile(self._key_file).changing():
            return kept_key(self._key_file)

    async def pair(
        self,
        name: str,
        key: str,
        account: int | None,
        address: str,
        earlier: Earlier = Earlier(),
        is_also: str = "",
    ) -> Machine:
        """Keep a machine that somebody allowed, under a name that no other one ever had
        here: whoever has a name has the conversations of that machine.

        The pairings that ``earlier`` proves end, and their names are free for it, as is
        that of the pairing ``is_also``, which the caller knows to be of the same machine.
        The name of a machine that never was paired it gets by the id of its worker.
        """
        host_key = public_of(await self.host_key())
        mine, former = await run_in_io_executor(self.store.of_account, account)
        proven = {
            one.id
            for one in [*mine, *former]
            if one.id == is_also or earlier.had(one.id, one.key, host_key)
        }
        own = {one.name for one in mine if one.id in proven}
        computers: list[str] = []
        try:
            host = await self._hosts.by_account(account)
            names = await self._hosts.names_of(account)
        except NotYetError:
            taken = {one.name for one in former if one.id not in proven}
        else:
            # Unless a machine with the pass code took the name since.
            former = [one for one in former if one.had_last(names.get(one.name))]
            paired = {one.name for one in [*mine, *former]}
            free = {one.name for one in former if one.id in proven} | {
                name
                for name, computer in names.items()
                if name not in paired and earlier.goes_on_as(computer)
            }
            taken = (names.keys() | paired) - free
            taken = (taken | host.alive_clients()) - own
            computers = earlier.computers_of({*names.values(), *host.knows_code.ids()})
        for one in mine:
            if one.id in proven:
                await self._part(one.id)
        return await run_in_io_executor(
            lambda: self.store.add(
                name,
                key,
                account,
                address,
                taken=taken,
                before=proven,
                computers=computers,
            )
        )

    async def is_known(self, pairing: str) -> bool:
        """Whether there is a machine with this pairing; it did not prove that yet."""
        return await run_in_io_executor(self.store.get, pairing) is not None

    async def keeps_name(self, host: HostEngine, name: str, computer: str) -> bool:
        """Whether a name of ``host`` is not for the worker ``computer`` with the pass code:
        a paired machine has it, also one that is off, or had it and was removed. In that
        case the worker of that machine itself may take it."""
        paired, former = await run_in_io_executor(self.store.with_name, name)
        former = [
            one
            for one in former
            if one.had_last(host.names.had_by(name)) and computer not in one.computers
        ]
        for one in [*paired, *former]:
            with suppress(NotYetError):
                if await self._hosts.by_account(one.account) is host:
                    return True
        return False

    async def let_in(
        self, conn: "LineConnection", hello: HelloPayload, address: str
    ) -> None:
        """Bring a machine that proves its pairing at ``address`` to its host, or refuse
        it. It has the name it was paired under, whatever it calls itself."""
        try:
            answer = ask_proof(conn, hello, await self.host_key(), address)
            proof = await asyncio.wait_for(answer, PROOF_SECONDS)
        except (ConnectionClosed, asyncio.TimeoutError):
            # Also one that only looked whether its host is here.
            await conn.close()
            return
        except (ControlError, EnvelopeDecodeError) as exc:
            logger.warning("a machine did not prove itself", error=str(exc))
            await conn.close()
            return
        machine = await run_in_io_executor(self.store.get, hello.pairing)
        if machine is None and proof.leaves:
            await say_ended(conn, hello)
            return
        if machine is None or not proof.is_by(machine.key):
            await refuse_removed(conn, hello)
            return
        if proof.leaves:
            await self.remove(machine.id)
            await say_ended(conn, hello)
            return
        hello = replace(hello, client_name=machine.name)
        try:
            host = await self._hosts.by_account(machine.account)
        except NotYetError as why:
            await put_off(conn, hello, why)
            return
        await host.accept(conn, hello, pairing=machine.id)
        if await run_in_io_executor(self.store.get, machine.id) is None:
            await host.remove_paired(machine.id)
        elif machine.id in host.paired_clients():
            self._look()
            await run_in_io_executor(
                self.store.came,
                machine.id,
                address,
                hello.machine,
            )

    async def remove(self, machine_id: str) -> Machine | None:
        """Take one machine away: its connection ends, and it cannot come back. Returns
        what was known of it."""
        known = await run_in_io_executor(self.store.remove, machine_id)
        await self._part(machine_id)
        if known is None:
            return None
        logger.info("Machine removed", client_name=known.name)
        with suppress(NotYetError):
            host = await self._hosts.by_account(known.account)
            if known.name not in host.alive_clients():
                host.unlisted.add(known.name)
        return known

    async def knows_code(self, machine: Machine) -> bool:
        """Whether the computer of ``machine`` ever joined with the pass code that is
        good now, and can still come in where that is accepted."""
        try:
            host = await self._hosts.by_account(machine.account)
        except NotYetError:
            return False
        ids = machine.computers or [""]
        return any(host.knows_code.means(machine.name, one) for one in ids)

    def rows(self) -> list[dict[str, Any]]:
        """The paired machines as the page shows them. Requires blocking for a moment."""
        connected = self._connected()
        return [
            {
                "id": one.id,
                "name": one.name,
                "account": one.account,
                "address": one.address,
                "added_at": one.added_at,
                "used_at": one.used_at,
                "came": one.used_at > one.added_at,
                "connected": one.id in connected,
            }
            for one in self.store.all()
        ]

    async def stop(self) -> None:
        """The server ends."""
        if self._looking is not None:
            self._looking.cancel()
            await asyncio.gather(self._looking, return_exceptions=True)

    def _engines(self) -> list[HostEngine]:
        hosts = (getattr(one, "host", None) for one in awake_services(self._app))
        return [host for host in hosts if host is not None]

    def _connected(self) -> dict[str, str]:
        """The pairings of the machines that are connected now, with their names."""
        found: dict[str, str] = {}
        for host in self._engines():
            found |= host.paired_clients()
        return found

    async def _part(self, machine_id: str) -> None:
        for host in self._engines():
            await host.remove_paired(machine_id)

    def _look(self) -> None:
        if self._looking is None or self._looking.done():
            self._looking = asyncio.create_task(self._part_from_removed())

    async def _part_from_removed(self) -> None:
        """End what machines have open that another server of this folder removed."""
        while here := set(self._connected()):
            await asyncio.sleep(LOOK_SECONDS)
            try:
                kept = await run_in_io_executor(self.store.ids)
            except OSError as exc:
                logger.warning("The paired machines are not read", error=str(exc))
                continue
            for machine_id in here - kept:
                await self._part(machine_id)


__all__ = ["PairedMachines"]
