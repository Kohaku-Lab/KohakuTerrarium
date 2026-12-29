"""The paired machines of one server: let in by their key, and out at once when removed."""

import asyncio
from collections.abc import Collection
from contextlib import suppress
from pathlib import Path
from typing import TYPE_CHECKING, Any

from kohakuterrarium.api._io_executor import run_in_io_executor
from kohakuterrarium.api.deps import awake_services
from kohakuterrarium.api.machines.hosts import Hosts
from kohakuterrarium.api.machines.paired.store import Machine, MachineStore
from kohakuterrarium.laboratory._internal.control import ControlError
from kohakuterrarium.laboratory._internal.envelope import EnvelopeDecodeError
from kohakuterrarium.laboratory._internal.handshake import (
    NotYetError,
    put_off,
    refuse_removed,
)
from kohakuterrarium.laboratory._internal.host import HostEngine
from kohakuterrarium.laboratory._internal.proof import ask_proof
from kohakuterrarium.laboratory._internal.protocol import HelloPayload
from kohakuterrarium.laboratory._internal.transport.base import ConnectionClosed
from kohakuterrarium.laboratory.pairing.keys import kept_key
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
        self.store = MachineStore(folder / "machines.json")
        self._key_file = folder / "host-key"
        self._key = ""
        self._reading_key = asyncio.Lock()
        self._app = app_state
        self._hosts = Hosts(app_state)
        self._looking: asyncio.Task[None] | None = None

    async def host_key(self) -> str:
        """The private key by which machines know this KT, made at the first use."""
        async with self._reading_key:
            self._key = self._key or await asyncio.to_thread(kept_key, self._key_file)
        return self._key

    async def pair(
        self,
        name: str,
        key: str,
        account: int | None,
        address: str,
        before: Collection[str],
        computers: Collection[str] = (),
    ) -> Machine:
        """Keep a machine that somebody allowed, under a name that is free.

        ``before`` are the pairings that computer says it had here, which end, and
        ``computers`` the ids of its workers.
        """
        kept = await run_in_io_executor(self.store.all)
        mine = [one for one in kept if one.account == account]
        before = [one.id for one in mine if one.id in before]
        try:
            connected = (await self._hosts.by_account(account)).alive_clients()
        except NotYetError:
            connected = set()
        here = self._connected()
        connected = connected - {here[one] for one in before if one in here}
        for one in before:
            await self._part(one)
        return await run_in_io_executor(
            lambda: self.store.add(
                name,
                key,
                account,
                address,
                taken=connected,
                before=before,
                computers=computers,
            )
        )

    async def let_in(
        self, conn: "LineConnection", hello: HelloPayload, address: str
    ) -> None:
        """Bring a machine that proves its pairing at ``address`` to its host, or refuse
        it."""
        try:
            answer = ask_proof(conn, hello, await self.host_key(), address)
            signed_by = await asyncio.wait_for(answer, PROOF_SECONDS)
        except (ConnectionClosed, asyncio.TimeoutError):
            # Also one that only looked whether its host is here.
            await conn.close()
            return
        except (ControlError, EnvelopeDecodeError) as exc:
            logger.warning("a machine did not prove itself", error=str(exc))
            await conn.close()
            return
        machine = await run_in_io_executor(self.store.get, hello.pairing)
        if machine is None or not signed_by(machine.key):
            await refuse_removed(conn, hello)
            return
        conn.trust()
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
                hello.client_name,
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
