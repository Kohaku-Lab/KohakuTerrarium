"""This computer as the host of a laboratory: its engine and what serves its workers."""

import asyncio
from collections.abc import AsyncIterator, Awaitable, Callable
from functools import partial
from pathlib import Path
from typing import Any, Protocol

from kohakuterrarium.laboratory._internal.host import HostEngine
from kohakuterrarium.laboratory._internal.membership import MembershipEvent
from kohakuterrarium.laboratory._internal.protocol import HOST_NODE_ID
from kohakuterrarium.laboratory._internal.transport.inproc import InProcTransport
from kohakuterrarium.laboratory.config import HostConfig
from kohakuterrarium.laboratory.delivery.shelf import HOST_SHELF, MessageShelf
from kohakuterrarium.machines.answers import (
    StudioCatalogAdapter,
    StudioForkHostAdapter,
    StudioForkLink,
    StudioIdentityAdapter,
    StudioManageHostAdapter,
    StudioManageLink,
    StudioSessionsHostAdapter,
    StudioSessionsLink,
    TeamNotesEar,
    TeamNotesLink,
    TerrariumBroadcastAdapter,
    TerrariumGroupAdapter,
    TerrariumGroupHostAdapter,
    TerrariumOutputWireAdapter,
)
from kohakuterrarium.machines.node.old_code import OldCode
from kohakuterrarium.session.mirror.writer import SessionMirrorWriter
from kohakuterrarium.terrarium.engine.engine import Terrarium
from kohakuterrarium.terrarium.multi_node.channels.subscribing import (
    NAMESPACE as CHANNELS,
)
from kohakuterrarium.terrarium.multi_node.routing import (
    is_starting,
    machines_missed,
    may_return,
)
from kohakuterrarium.terrarium.multi_node.service import MultiNodeTerrariumService
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.limits import Limits
from kohakuterrarium.utils.logging import get_logger

end_unused = deferred("kohakuterrarium.hypha.pool:end_unused")

logger = get_logger(__name__)

HEARTBEAT_TIMEOUT_SECONDS = 30.0
TELL_SECONDS = 5.0

# What to do when a worker joins, given the service and the name of the worker.
OnJoin = Callable[[MultiNodeTerrariumService, str], Awaitable[None]]


class PartsProtocol(Protocol):
    """Makes branches of what machines recorded of sessions that others have now."""

    async def begin(self) -> None: ...

    def close(self) -> None: ...


class HostNode:
    """An engine of this computer and the workers that join it.

    It works without a running loop until :meth:`open`; workers can join after that.
    Two of them share nothing: not a route, a channel, a name or a copy of a session.
    ``on_join`` runs for each worker that joins, and after it ``while_there``, both
    until it leaves. ``before_end`` ends what works with ``engine``, before that stops.
    ``engine`` is None in :class:`~kohakuterrarium.machines.node.apart.node.ApartNode`,
    whose creatures run in another process.
    """

    def __init__(
        self,
        engine: Terrarium | None,
        session_dir: str | Path,
        *,
        version: str = "",
        on_join: OnJoin | None = None,
        while_there: OnJoin | None = None,
        before_end: Callable[[Terrarium], Awaitable[None]] | None = None,
    ) -> None:
        self.engine = engine
        self._before_end = before_end
        self.session_dir = Path(session_dir)
        self.laboratory = HostEngine(
            HostConfig(heartbeat_timeout_seconds=HEARTBEAT_TIMEOUT_SECONDS),
            InProcTransport(),
            framework_version=version,
        )
        self.service = MultiNodeTerrariumService(host=self.laboratory, engine=engine)
        self.record = self.service._record
        self.mirror = self.service.mirror = SessionMirrorWriter(
            self.laboratory,
            self.session_dir / "mirror",
            is_here=lambda session_id: self.service.is_here(graph_id=session_id),
            clock_ahead=self.laboratory.clock_ahead,
        )
        self._shelf = MessageShelf(self.session_dir / HOST_SHELF)
        self.service.messages.keep_on(self._shelf.line("typed"))
        self._read_notes()
        self.record.saved_owner = self.mirror.owner_of
        self.record.saved_title = self.mirror.title_of
        self.record.saved_ends = self.mirror.ends_left_by
        # What creatures here send to other machines.
        self._senders: tuple[Any, ...] = ()
        wires = self._output_wires()
        self.managers = StudioManageHostAdapter(self.laboratory)
        self._adapters: tuple[Any, ...] = (
            StudioIdentityAdapter(self.laboratory),
            StudioCatalogAdapter(self.laboratory, is_host=True),
            TerrariumGroupHostAdapter(self.service.group, self.laboratory),
            TeamNotesEar(self.laboratory, self.service.team_sync.wake),
            StudioForkHostAdapter(self.service, self.session_dir, self.laboratory),
            StudioSessionsHostAdapter(self.session_dir, self.laboratory),
            self.managers,
            wires,
        )
        if engine is not None:
            channels = TerrariumBroadcastAdapter(engine, self.laboratory)
            group = TerrariumGroupAdapter(engine, self.laboratory)
            notes = TeamNotesLink(engine, self.laboratory)
            self._senders = (channels, wires, group)
            link = StudioManageLink(engine, self.laboratory)
            forks = StudioForkLink(engine, self.laboratory)
            sessions = StudioSessionsLink(engine, self.laboratory)
            self._adapters += (channels, group, notes, link, forks, sessions)
        # What brings in the parts of sessions that machines recorded alone.
        self.parts: PartsProtocol | None = None
        self._on_join = on_join
        self._while_there = while_there
        self._membership: asyncio.Task | None = None
        self._stopped = False
        # What of updated packages its creatures do not use yet.
        self.old_code = OldCode()

    def _output_wires(self) -> TerrariumOutputWireAdapter:
        wires = TerrariumOutputWireAdapter(self.engine, self.laboratory)
        wires.set_names(self.service.names)
        wires.set_cluster_members(
            lambda graph_id: self.record.team_of(self.service, graph_id)
        )
        wires.set_away_at(self.record.away_at)
        wires.set_may_return(partial(may_return, self.service))
        wires.set_missed(lambda graph_id: machines_missed(self.service, graph_id))
        wires.set_is_starting(
            lambda creature_id: is_starting(self.service, creature_id)
        )
        wires.set_has_peers(self.has_workers)
        return wires

    def has_workers(self) -> bool:
        """Whether a worker is connected, or was and may come back."""
        return bool(self.service.connected_nodes() or self.record.left)

    def has_creatures(self) -> bool:
        """Whether creatures run on this computer."""
        return bool(self.engine.list_creatures())

    async def begin(self) -> None:
        """Have the creatures run, and their group prompts be up to date, from now on."""
        self._read_waiting()
        self.engine._runtime_prompt.attach()

    @property
    def is_limited(self) -> bool:
        """Whether the creatures were made for a limited account."""
        return self.engine.limits is not None

    @property
    def acts_for_host(self) -> bool:
        """Whether the creatures are those of whoever runs this KT."""
        return self.engine.host_resources and self.engine.limits is None

    def set_rights(self, host_resources: bool, limits: Limits | None) -> None:
        """Change what the creatures may use, also for those that run."""
        self.engine.set_host_resources(host_resources)
        if limits is not None or self.engine.limits is not None:
            self.engine.set_limits(limits)

    def wake(self) -> None:
        """Have what runs the creatures ready soon; somebody needs it (any thread)."""

    def log_paths(self) -> list[Path]:
        """The log files of its own processes, the newest last; the server's is none."""
        return []

    async def open(self) -> HostEngine:
        """Let workers join from now on, and return what they join."""
        if self._stopped:
            raise RuntimeError("the node was stopped")
        if self._membership is None:
            events = self.laboratory.membership.subscribe()
            self._membership = asyncio.create_task(
                follow_workers(self.service, events, self._on_join, self._while_there)
            )
            self._read_notes()
            await self.laboratory.start(listen=False)
            self.service.messages.restore()
            self._read_waiting()
            if self.parts is not None:
                await self.parts.begin()
        return self.laboratory

    def _read_waiting(self) -> None:
        """Go on with what creatures here said to other machines before.

        Before any of them speaks, and again before the first worker joins.
        """
        for sender in self._senders:
            sender.keep_on(self._shelf)

    def _read_notes(self) -> None:
        """Know what is on disk about machines that are away, blocked or disconnected.

        Again before the first worker joins: another process may have added to it.
        """
        self.laboratory.blocked.keep_on(self._shelf.line("blocked"))
        self.laboratory.parted.keep_on(self._shelf.line("parted"))
        self.laboratory.unlisted.keep_on(self._shelf.line("unlisted"))
        self.laboratory.knows_code.keep_on(self._shelf.line("pass-code"))
        self.laboratory.names.keep_on(self._shelf.line("names"))
        self.record.renamed_channels.keep_on(self._shelf.line("renames"))
        self.record.deleted_channels.keep_on(self._shelf.line("channels"))
        self.record.removed_creatures.keep_on(self._shelf.line("creatures"))
        self.record.line_limits.keep_on(self._shelf.line("limits"))
        self.record.heirs.keep_on(self._shelf.line("heirs"))

    async def stop(self) -> None:
        """Part from the workers and stop the engine; every part, whatever fails."""
        if self._stopped:
            return
        self._stopped = True
        if self._before_end is not None:
            await _try_to_end(partial(self._before_end, self.engine))
        if self._membership is not None:
            self._membership.cancel()
            await asyncio.gather(self._membership, return_exceptions=True)
        if self.parts is not None:
            self.parts.close()
        for close in (self.mirror.close, *(one.detach for one in self._adapters)):
            _try_to(close)
        for stop in (
            self.service.shutdown,
            self._stop_creatures,
            end_unused,
            self.laboratory.stop,
        ):
            await _try_to_end(stop)
        self._shelf.close()

    async def _stop_creatures(self) -> None:
        """Stop what runs the creatures, where the service has not done that."""


async def follow_workers(
    service: MultiNodeTerrariumService,
    events: AsyncIterator[tuple[MembershipEvent, str]],
    on_join: OnJoin | None = None,
    while_there: OnJoin | None = None,
) -> None:
    """Have ``service`` know the workers that join and leave, until cancelled."""
    joined: dict[str, asyncio.Task] = {}
    try:
        async for event, node_id in events:
            if event == MembershipEvent.JOINED:
                service.add_remote(node_id)
                if on_join is not None:
                    service._record.joining.add(node_id)
                    joined[node_id] = asyncio.create_task(
                        _greet(on_join, service, node_id, while_there)
                    )
            elif event in (MembershipEvent.LEFT, MembershipEvent.LOST):
                service.drop_remote(node_id)
                service._record.joining.discard(node_id)
                if node_id in joined:
                    joined.pop(node_id).cancel()
    except Exception:
        logger.exception("workers that join or leave are not noticed any more")
    finally:
        for task in joined.values():
            task.cancel()
        await asyncio.gather(*joined.values(), return_exceptions=True)


async def _greet(
    on_join: OnJoin,
    service: MultiNodeTerrariumService,
    node_id: str,
    while_there: OnJoin | None,
) -> None:
    try:
        await on_join(service, node_id)
    except Exception:
        logger.exception("a worker that joined was not taken in", node_id=node_id)
        # Nobody brings back what ended there any more, so it is not on its way.
        service._record.returns.settling.discard(node_id)
    service._record.joining.discard(node_id)
    await _send_what_waits(service)
    if while_there is not None:
        try:
            await while_there(service, node_id)
        except Exception:
            logger.exception("nothing is tried again for a worker", node_id=node_id)


async def _send_what_waits(service: MultiNodeTerrariumService) -> None:
    """Have every machine try at once what it holds for one that was away.

    One that does not know the order, or is silent, tries by itself a little later.
    """
    service.messages.try_now()
    host, nodes = service._host, list(service.connected_nodes())
    if service.local is not None or host.has_own_node:
        nodes.append(HOST_NODE_ID)
    orders = (
        host.request(
            to_node=node, namespace=CHANNELS, type="try_now", timeout=TELL_SECONDS
        )
        for node in nodes
    )
    await asyncio.gather(*orders, return_exceptions=True)


async def _try_to_end(stop: Callable[[], Awaitable[Any]]) -> None:
    try:
        await stop()
    except Exception:
        logger.exception("a part of the node did not stop")


def _try_to(close: Callable[[], None]) -> None:
    try:
        close()
    except Exception:
        logger.exception("a part of the node did not close")


__all__ = ["HostNode", "follow_workers"]
