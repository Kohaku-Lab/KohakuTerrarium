"""TerrariumService over this computer and N remote worker nodes.

``MultiNodeTerrariumService`` is what Studio holds on every server. It composes a
dict ``{node_id: service}``: ``"_host"`` is the :class:`LocalTerrariumService` of
the engine in this process, every other entry a :class:`RemoteTerrariumService`
for a connected worker. A service without an engine only routes to workers.

It keeps:

- A ``creature_id → home_node`` registry rebuilt from ``list_creatures``
  fan-out, and kept up-to-date as ``add_creature`` / ``remove_creature``
  succeed. The local engine is asked itself, never through this registry.
- The forwarders for channels and output wires that cross nodes, which hang on
  the local engine (``_broadcast_adapter``, ``_output_wire_adapter``).

Routing rules — global reads fan out across the nodes + union; per-creature ops
resolve the home node first.

Streaming methods (``chat``, ``subscribe``) yield from whichever
node owns the creature (chat) or fan out across all nodes
(subscribe).
"""

import asyncio
from collections.abc import AsyncIterator, Callable, Collection, Mapping
from functools import partial
from typing import Any

from kohakuterrarium.core.channel import generate_message_id
from kohakuterrarium.laboratory._internal.host import HostEngine
from kohakuterrarium.laboratory.delivery.held import Delivery
from kohakuterrarium.laboratory.streams import StreamDemux
from kohakuterrarium.terrarium.drive.multi_node.homes import DriveRouteCache
from kohakuterrarium.terrarium.drive.multi_node.ops import MultiNodeDriveServiceMixin
from kohakuterrarium.terrarium.drive.service.protocol import (
    DriveServiceUnsupportedMixin,
)
from kohakuterrarium.terrarium.service.limited import rights_here
from kohakuterrarium.terrarium.service.history_remote import (
    MultiNodeHistoryServiceMixin,
)
from kohakuterrarium.terrarium.engine.engine import Terrarium
from kohakuterrarium.terrarium.events import (
    ConnectionResult,
    DisconnectionResult,
    EngineEvent,
    EventFilter,
)
from kohakuterrarium.terrarium.multi_node.away.absent import missed_creature
from kohakuterrarium.terrarium.multi_node.bridges import hear_again
from kohakuterrarium.terrarium.multi_node.channels.edits import (
    remove_channel as _cluster_remove_channel,
    update_channel as _cluster_update_channel,
)
from kohakuterrarium.terrarium.multi_node.channel_rename import (
    rename_channel as _cluster_rename_channel,
)
from kohakuterrarium.terrarium.multi_node.channels.reading import (
    channel_history as _cluster_channel_history,
    ask_members,
    cluster_members_for as _cluster_members_for_fn,
    list_channels as _cluster_list_channels,
    part_there,
    part_with_channel,
)
from kohakuterrarium.terrarium.multi_node.clocks import clock_ahead, goes_on_here
from kohakuterrarium.terrarium.multi_node.cluster import fold_clusters, leading_name
from kohakuterrarium.terrarium.multi_node.own.directory import OwnDirectory
from kohakuterrarium.terrarium.multi_node.own.service import OwnNodeService
from kohakuterrarium.terrarium.multi_node.channels.replication import (
    cross_node_connect,
    cross_node_disconnect,
    ensure_channel_replicated,
    wire_in_team,
)
from kohakuterrarium.terrarium.multi_node.claims import IdClaim
from kohakuterrarium.terrarium.multi_node.group.host import GroupHost
from kohakuterrarium.terrarium.multi_node.group.limits import spread_limits
from kohakuterrarium.terrarium.multi_node.group.settle import (
    change_and_settle,
    heard_by_others,
    join_channels,
)
from kohakuterrarium.terrarium.multi_node.channels.joining import (
    members_of,
    wire_from_elsewhere,
)
from kohakuterrarium.terrarium.multi_node.looks import look_for, looks_beyond
from kohakuterrarium.terrarium.multi_node.names import NodeNames
from kohakuterrarium.terrarium.multi_node.record import (
    HOST_NODE,
    HostRecord,
    SettingsKeeper,
    TeamKeeper,
    changing_teams,
    teams_changed,
)
from kohakuterrarium.terrarium.multi_node.runtime_options import (
    MultiNodeRuntimeOptionsMixin,
)
from kohakuterrarium.terrarium.multi_node.routing import (
    GraphHomeIntegrityError,
    creature_graph_id,
    graph_homes,
    is_here,
    is_missed,
    purge_node_caches,
    resolve_cluster_target,
    resolve_graph_home,
    resolve_home,
    route_per_creature,
    runtime_graph_snapshot_fanout,
    stream_subscribe,
)
from kohakuterrarium.terrarium.multi_node.soon import ask_soon, list_soon
from kohakuterrarium.terrarium.multi_node.taking import bind_home, list_creatures_of
from kohakuterrarium.terrarium.multi_node.sending import (
    Message,
    MessagesToWorkers,
    Target,
    sends,
)
from kohakuterrarium.terrarium.multi_node.team import TeamSync
from kohakuterrarium.terrarium.multi_node.team_name import TeamNamer, one_name
from kohakuterrarium.session.history.raw import UserMessageSelector
from kohakuterrarium.terrarium.service.remote import RemoteTerrariumService
from kohakuterrarium.terrarium.service.service import (
    CreatureInfo,
    LocalTerrariumService,
    TerrariumService,
)
from kohakuterrarium.session.mirror.writer import SessionMirrorWriter
from kohakuterrarium.terrarium.service.dto import BranchMutationResult, SentToChannel
from kohakuterrarium.terrarium.service.guests import MultiNodeGuestServiceMixin
from kohakuterrarium.terrarium.service.node.calls import MultiNodeCallsMixin
from kohakuterrarium.terrarium.service.pearls import MultiNodePearlServiceMixin
from kohakuterrarium.terrarium.service.subagent import MultiNodeSubagentServiceMixin
from kohakuterrarium.terrarium.graph.topology import (
    ChannelInfo,
    GraphTopology,
    TopologyDelta,
)
from kohakuterrarium.terrarium.tools.group import sync_group_tools
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


class CrossNodeNotSupportedError(RuntimeError):
    """Raised for operations that cannot be routed across nodes."""


@sends("channel")
async def _send_to_channel(worker: TerrariumService, message: Message) -> Any:
    body = message.body
    return await worker.send_channel_message(
        body["session_id"],
        body["channel"],
        body["content"],
        sender=body["sender"],
        message_id=body["message_id"],
        reply_to=body.get("reply_to"),
        sender_id=body.get("sender_id"),
        outside=body.get("outside"),
    )


class MultiNodeTerrariumService(
    MultiNodeCallsMixin,
    MultiNodeHistoryServiceMixin,
    MultiNodePearlServiceMixin,
    MultiNodeGuestServiceMixin,
    MultiNodeSubagentServiceMixin,
    MultiNodeDriveServiceMixin,
    MultiNodeRuntimeOptionsMixin,
    DriveServiceUnsupportedMixin,
):
    """The TerrariumService of a server: this computer and the connected workers.

    Drive ops route to the graph-repository home node via
    ``MultiNodeDriveServiceMixin`` + the ``drive_id -> home_node`` route cache.
    """

    def __init__(
        self,
        *,
        host: HostEngine,
        engine: Terrarium | None = None,
    ) -> None:
        self._host = host
        # The node of this computer when its engine runs in this process.
        self.local = LocalTerrariumService(engine) if engine is not None else None
        # What it runs, when its engine has a process of its own.
        self.directory: OwnDirectory | None = None
        self._demux = StreamDemux(host)
        # Writes the copies of the workers' sessions, when somebody keeps them.
        self.mirror: SessionMirrorWriter | None = None
        # Set where the sessions are saved.
        self.saved_teams: TeamKeeper | None = None
        self.team_names: TeamNamer | None = None
        self.host_settings: SettingsKeeper | None = None
        # Per worker, why it did not answer the last creature list.
        self._unanswered: dict[str, str] = {}
        # (worker, id) of what a worker names although another one runs it.
        self._disputed: set[tuple[str, str]] = set()
        self._record = HostRecord()
        # (worker, graph) of the copies that are being stopped.
        self._retiring: dict[tuple[str, str], asyncio.Task] = {}
        # Every node by name, this computer among them.
        self._remotes: dict[str, TerrariumService] = {}
        # Called with the name of a worker that joined.
        self.on_remote: list[Callable[[str], None]] = []
        # Called when a worker is gone, or has said after joining what it runs.
        self.on_machines: list[Callable[[], None]] = []
        if self.local is not None:
            self._remotes[HOST_NODE] = self.local
            self.local.engine.looks_beyond = partial(looks_beyond, self)
        self.messages = MessagesToWorkers(
            host,
            self._remotes,
            self._home_for,
            is_missed=partial(is_missed, self),
        )
        # Answers the group tools of a graph on several workers.
        self.group = GroupHost(self)
        self._membership_epoch = 0
        self._home: dict[str, str] = {}  # creature_id → node_id
        self._drive_routes = DriveRouteCache()  # drive/delivery/proposal → home
        # name → (node_id, creature_id).  Populated as a side effect of
        # ``list_creatures``.  Read by the controller's
        # :class:`TerrariumOutputWireAdapter` target resolver to route
        # cross-node output-wiring emits without an async hop.
        self._creature_name_cache: dict[str, set[tuple[str, str, str]]] = {}
        self.names = NodeNames(self)
        # The starts and resumes now running, with the creature ids they claim.
        self._id_claims: list[IdClaim] = []
        # Cross-node subscription bookkeeping — keyed by
        # ``(my_node, peer_node, graph_id, channel)`` to my graphs that hear.
        self._cross_subs: dict[tuple[str, str, str, str], frozenset[str]] = {}
        # Cluster-graph linkage: a set of unordered pairs of
        # ``(node_id, engine_graph_id)`` tuples that have been linked
        # by a cross-node channel replication.  ``runtime_graph_snapshot``
        # does a union-find over this set to render multiple engine
        # graphs as ONE cluster graph in the UI — the
        # "Laboratory makes N terrariums look like 1" principle.  An
        # ordinary single-host graph has no entries here and renders
        # as itself.
        self._cluster_links: set[frozenset[tuple[str, str]]] = set()
        # Multiple channels can bridge the same pair of worker graphs. Keep the
        # cluster folded until the final bridge is removed.
        self._cluster_link_refs: dict[frozenset[tuple[str, str]], int] = {}
        self._cluster_mutation_lock = asyncio.Lock()
        self.team_sync = TeamSync(self)
        # Studio-tier session metadata lookup, injected at boot — used
        # to enrich ``runtime_graph_snapshot`` graphs with name / kind.
        self._runtime_graph_meta_lookup = None

    @property
    def node_id(self) -> str:
        return HOST_NODE

    @property
    def engine(self) -> Terrarium:
        """The engine of this computer; it does not know the creatures of workers."""
        if self.local is None:
            raise RuntimeError("the engine of this service is not in this process")
        return self.local.engine

    def use_node_process(self, directory: OwnDirectory) -> None:
        """Have the creatures of this computer run in the node process behind the host."""
        if self.local is not None:
            raise RuntimeError("this service has an engine in this process")
        self.directory = directory
        self._remotes[HOST_NODE] = OwnNodeService(
            self._host, directory, demux=self._demux
        )

    def set_runtime_graph_meta_lookup(self, lookup) -> None:
        """Inject the studio-tier ``session_id -> meta dict`` lookup.

        Mirrors :meth:`LocalTerrariumService.set_runtime_graph_meta_lookup`
        so ``runtime_graph_snapshot`` can annotate each worker-sourced
        graph with its studio name / kind / created_at.
        """
        self._runtime_graph_meta_lookup = lookup

    @property
    def demux(self) -> StreamDemux:
        return self._demux

    @property
    def host(self) -> HostEngine:
        """The Lab host this service drives.  Used by NodeHandle to issue
        APP requests against remote workers."""
        return self._host

    # ------------------------------------------------------------------
    # Membership management — call these as clients join/leave.
    # ------------------------------------------------------------------

    def add_remote(self, node_id: str) -> RemoteTerrariumService:
        """Register a connected client as a remote terrarium.

        Schedules a background ``list_creatures`` fan-out so the
        cluster-wide ``_creature_name_cache`` warms up before the
        first cross-node output-wiring emit (the resolver is sync
        and can't pull this on demand).
        """
        if node_id in self._remotes:
            return self._remotes[node_id]
        remote = RemoteTerrariumService(self._host, node_id, demux=self._demux)
        self._remotes[node_id] = remote
        self._membership_epoch = getattr(self, "_membership_epoch", 0) + 1
        for tell in tuple(self.on_remote):
            tell(node_id)
        for creature in self.local.engine.list_creatures() if self.local else ():
            # Its spawn tool names machines from the first worker on.
            sync_group_tools(creature)
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            return remote
        loop.create_task(self._warm_caches_on_join(node_id))
        return remote

    async def _warm_caches_on_join(self, node_id: str) -> None:
        """Best-effort cache refresh after a worker joins."""
        try:
            await self.list_creatures()
        except Exception:
            logger.debug("warm-cache list_creatures failed on %s", node_id)
        self._tell_machines()

    def drop_remote(self, node_id: str) -> None:
        """Remove a client and purge every per-node cache.

        Delegates to :func:`multi_node_routing.purge_node_caches`, then drops the
        Drive route cache's active routes (sticky last-home survives so a read can
        still report "home offline").
        """
        if node_id not in self._remotes:
            return
        purge_node_caches(self, node_id)
        self.group.kin.forget(node_id)
        self._drive_routes.purge_node(node_id)
        self._membership_epoch = getattr(self, "_membership_epoch", 0) + 1
        teams_changed(self)
        self._tell_machines()

    def _tell_machines(self) -> None:
        for tell in tuple(self.on_machines):
            tell()

    def connected_nodes(self) -> tuple[str, ...]:
        """The connected workers; this computer is not among them."""
        return tuple(node for node in list(self._remotes) if node != HOST_NODE)

    def unanswered_nodes(self) -> dict[str, str]:
        """Connected workers that did not answer the last creature list, and why."""
        return dict(self._unanswered)

    def place_away(self, session_id: str, name: str) -> tuple[str, str] | None:
        """Graph and worker of a creature that the session's team misses."""
        team = self._record.team_of(self, session_id)
        if (found := self._record.place_away(name, team)) is not None:
            return found
        missed = missed_creature(self, name, session_id)
        return missed and (missed[0][1], missed[0][0])

    def service_for(self, node_id: str) -> TerrariumService:
        """The service of this computer (``"_host"``) or of a connected worker."""
        svc = self._remotes.get(node_id)
        if svc is None:
            raise KeyError(f"node {node_id!r} is not connected")
        return svc

    # ------------------------------------------------------------------
    # Global reads — fan out across workers, then union.
    # ------------------------------------------------------------------

    async def list_creatures(
        self, *, nodes: Collection[str] | None = None
    ) -> tuple[CreatureInfo, ...]:
        """The creatures of every node, those of a late one as it told them last.

        With ``nodes`` those of these nodes, each of which is waited for.
        """
        if nodes is not None:
            return await list_creatures_of(self, nodes)
        found, _late = await list_soon(self)
        return found

    async def list_graphs(self) -> tuple[GraphTopology, ...]:
        results: list[GraphTopology] = []
        for node_id, answer in await ask_soon(
            self, [(n, "graphs", svc.list_graphs) for n, svc in self._remotes.items()]
        ):
            if isinstance(answer, BaseException):
                logger.warning("list_graphs failed on %s", node_id, exc_info=answer)
            else:
                results.extend(answer)
        return tuple(results)

    async def status_snapshot(self) -> dict[str, Any]:
        snap: dict[str, Any] = {}
        for node_id, answer in await ask_soon(
            self,
            [(n, "status", svc.status_snapshot) for n, svc in self._remotes.items()],
        ):
            if isinstance(answer, BaseException):
                logger.warning("status_snapshot failed on %s", node_id, exc_info=answer)
                answer = {"error": "unreachable"}
            snap[node_id] = answer
        return snap

    # ------------------------------------------------------------------
    # Per-creature reads — resolve home first.
    # ------------------------------------------------------------------

    async def get_creature_info(self, creature_id: str) -> CreatureInfo | None:
        try:
            return await self._route_per_creature(
                creature_id, lambda svc: svc.get_creature_info(creature_id)
            )
        except KeyError:
            return None

    async def creature_status(self, creature_id: str) -> dict[str, Any] | None:
        try:
            return await self._route_per_creature(
                creature_id, lambda svc: svc.creature_status(creature_id)
            )
        except KeyError:
            return None

    async def get_graph(self, graph_id: str) -> GraphTopology | None:
        """A graph; while its machine is away, another part of its team."""
        graph_id = part_there(self, graph_id)
        try:
            node_id = await self._resolve_graph_home(graph_id)
        except KeyError:
            return None
        return await self.service_for(node_id).get_graph(graph_id)

    async def list_channels(self, graph_id: str) -> tuple[ChannelInfo, ...]:
        """Thin delegator to :func:`multi_node_channels.list_channels`."""
        return await _cluster_list_channels(self, graph_id)

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    async def add_creature(
        self,
        config: Any,
        *,
        graph_id: str | None = None,
        creature_id: str | None = None,
        is_privileged: bool | None = None,
        parent_creature_id: str | None = None,
        start: bool = True,
        pwd: str | None = None,
        llm: Any = None,
        on_node: str = HOST_NODE,
        name: str | None = None,
        enroll: bool = False,
        defaults: dict[str, Any] | None = None,
        deployed: str = "",
        placed: dict[str, Any] | None = None,
    ) -> CreatureInfo:
        """Spawn a creature, routed to ``on_node``.

        ``on_node`` is this computer or one of :meth:`connected_nodes`.
        ``name`` is the user's chosen display-name override, threaded to
        the target node so the spawned creature carries it. A worker gives it the
        module ``defaults`` before it starts. ``deployed`` is the folder there that
        was sent for this creature, ``placed`` as in :meth:`RemoteTerrariumService.add_creature`.
        """
        svc = self.service_for(on_node)
        more = {"defaults": defaults} if defaults else {}
        if deployed:
            more["deployed"] = deployed
        if placed:
            more |= {"placed": placed} if on_node != HOST_NODE else placed
        if on_node != HOST_NODE:
            more["look"] = look_for(self, graph_id or "")
        info = await svc.add_creature(
            config,
            graph_id=graph_id,
            creature_id=creature_id,
            is_privileged=is_privileged,
            parent_creature_id=parent_creature_id,
            start=start,
            pwd=pwd,
            llm=llm,
            name=name,
            enroll=enroll,
            **more,
        )
        if on_node == HOST_NODE:
            return info
        if graph_homes(self).get(info.graph_id, on_node) != on_node:
            raise GraphHomeIntegrityError(
                f"{on_node!r} answered with graph {info.graph_id!r} of another worker"
            )
        self.take_in(info, on_node)
        return info

    def take_in(self, info: CreatureInfo, on_node: str) -> None:
        """Know a creature that was just added on a worker, before the next list."""
        if not bind_home(self, info.creature_id, on_node):
            return
        identity = (info.graph_id, on_node, info.creature_id)
        self._creature_name_cache.setdefault(info.creature_id, set()).add(identity)
        self._creature_name_cache.setdefault(info.name, set()).add(identity)
        config_name = getattr(info, "config_name", None)
        if config_name:
            self._creature_name_cache.setdefault(config_name, set()).add(identity)
        self._record.add_creature(on_node, info)
        teams_changed(self)

    async def remove_creature(
        self, creature_id: str, *, subtree: bool = False
    ) -> list[dict[str, str]]:
        waiting = await self.group.remove(creature_id, subtree=subtree)
        if waiting is not None:
            return waiting
        await self._route_per_creature(
            creature_id, lambda svc: svc.remove_creature(creature_id, subtree=subtree)
        )
        self.forget_creature(creature_id)
        return []

    def forget_creature(self, creature_id: str) -> None:
        """Drop what is known of a creature that was removed."""
        self._home.pop(creature_id, None)
        self._record.drop_creature(creature_id)
        # Also purge every name-cache entry whose value's creature_id
        # matches the removed creature.  The sync output-wire resolver
        # reads this cache without an async hop, so a stale entry would
        # keep routing emits to the dead address until the next
        # ``list_creatures`` fan-out.
        for key, entries in list(self._creature_name_cache.items()):
            retained = {entry for entry in entries if entry[2] != creature_id}
            if retained:
                self._creature_name_cache[key] = retained
            else:
                self._creature_name_cache.pop(key, None)
        teams_changed(self)

    async def set_spawn_budget(
        self, creature_id: str, **limits: int | float | str
    ) -> None:
        await self._route_per_creature(
            creature_id, lambda svc: svc.set_spawn_budget(creature_id, **limits)
        )
        await spread_limits(self, creature_id, limits)

    async def start_creature(self, creature_id: str) -> None:
        if await self.group.start(creature_id):
            return
        async with self._record.removed_creatures.set_aside(creature_id):
            await self._route_per_creature(
                creature_id, lambda svc: svc.start_creature(creature_id)
            )

    async def stop_creature(self, creature_id: str) -> list[dict[str, str]]:
        waiting = await self.group.stop(creature_id)
        if waiting is not None:
            return waiting
        await self._route_per_creature(
            creature_id, lambda svc: svc.stop_creature(creature_id)
        )
        return []

    async def shutdown(self) -> None:
        """Stop sending, then stop the engine of this computer.

        The engines of workers live in their own processes; the host's transport
        is stopped by its owner.
        """
        self.messages.close()
        self._record.late.close()
        await self.group.kin.close()
        await self.team_sync.close()
        if (teams := getattr(self, "saved_teams", None)) is not None:
            await teams.close()
        if self.local is not None:
            await self.local.shutdown()

    # ------------------------------------------------------------------
    # Channel mutations route through the graph's home worker.
    # Cross-node creature wiring is coordinated separately through replication.
    # ------------------------------------------------------------------

    async def add_channel(
        self,
        graph_id: str,
        name: str,
        description: str = "",
    ) -> ChannelInfo:
        graph_id = part_there(self, graph_id)
        node_id = await self._resolve_graph_home(graph_id)
        self._record.deleted_channels.is_back(graph_id, name)
        return await self.service_for(node_id).add_channel(graph_id, name, description)

    async def rename_channel(
        self, graph_id: str, old: str, new: str, *, team: Collection[str] = ()
    ) -> str:
        """Rename a channel on every machine; ``team`` is known here and not needed."""
        name = await _cluster_rename_channel(self, graph_id, old, new)
        await hear_again(self)
        return name

    async def update_channel(
        self,
        graph_id: str,
        name: str,
        *,
        description: str | None = None,
        closed: bool | None = None,
        attention: dict[str, Any] | None = None,
    ) -> ChannelInfo:
        graph_id = await part_with_channel(self, graph_id, name)
        return await _cluster_update_channel(
            self,
            graph_id,
            name,
            description=description,
            closed=closed,
            attention=attention,
        )

    async def remove_channel(self, graph_id: str, name: str) -> TopologyDelta:
        graph_id = await part_with_channel(self, graph_id, name)
        return await _cluster_remove_channel(self, graph_id, name)

    async def channel_history(
        self,
        graph_id: str,
        name: str,
        *,
        limit: int | None = None,
        recorded: bool = False,
    ) -> list[dict[str, Any]]:
        """Thin delegator to :func:`multi_node_channels.channel_history`."""
        return await _cluster_channel_history(
            self, graph_id, name, limit=limit, recorded=recorded
        )

    def is_here(self, *, creature_id: str = "", graph_id: str = "") -> bool:
        """Whether this computer runs the creature or the graph."""
        return is_here(self, creature_id=creature_id, graph_id=graph_id)

    def home_of(self, creature_id: str) -> str | None:
        """The connected node that runs a creature, as far as is known."""
        if self.is_here(creature_id=creature_id):
            return HOST_NODE
        node = self._home.get(creature_id)
        return node if node in self._remotes and node != HOST_NODE else None

    def _home_for(self, target: Target) -> str | None:
        """The connected worker of a creature, or of a session and its channel."""
        if isinstance(target, str):
            return self.home_of(target)
        return graph_homes(self).get(target[0])

    async def send_channel_message(
        self,
        graph_id: str,
        name: str,
        content: str | list[dict[str, Any]],
        *,
        sender: str = "human",
        message_id: str = "",
        reply_to: str | None = None,
        sender_id: str | None = None,
        outside: Mapping[str, str] | None = None,
    ) -> SentToChannel:
        """Send to a channel; for a worker that is silent or away the message waits."""
        graph_id = await part_with_channel(self, graph_id, name)
        node_id = self._record.holder(graph_id)
        if node_id is None:
            node_id = await self._resolve_graph_home(graph_id)
            remote = self.service_for(node_id)
            if node_id == HOST_NODE or not remote.knows_message_ids:
                return await remote.send_channel_message(
                    graph_id,
                    name,
                    content,
                    sender=sender,
                    message_id=message_id,
                    reply_to=reply_to,
                    sender_id=sender_id,
                    outside=outside,
                )
        message_id = message_id or generate_message_id()
        body = {
            "session_id": graph_id,
            "channel": name,
            "content": content,
            "sender": sender,
            "message_id": message_id,
            "reply_to": reply_to,
            "sender_id": sender_id,
            "outside": dict(outside or {}),
        }
        message = Message("channel", (graph_id, name), body, node_id, rights_here())
        if await self.messages.put(message) is Delivery.HELD:
            return SentToChannel(message_id, held_for=(node_id,))
        if message.failure is not None:
            raise message.failure
        return message.answer

    async def connect(
        self,
        sender_id: str,
        receiver_id: str,
        *,
        channel: str | None = None,
        into: str | None = None,
    ) -> ConnectionResult:
        async with changing_teams(self):
            sender_home = await self._resolve_home(sender_id)
            receiver_home = await self._resolve_home(receiver_id)
            if sender_home is None:
                raise KeyError(sender_id)
            if receiver_home is None:
                raise KeyError(receiver_id)
            async with one_name(self, sender_id, receiver_id, into=into):
                if sender_home != receiver_home:
                    connected = await cross_node_connect(
                        self,
                        sender_id,
                        receiver_id,
                        sender_home,
                        receiver_home,
                        channel,
                    )
                    # Others of the team may be on the same channel.
                    team = self._record.team_of(self, connected.graph_id)
                    if len(team) > 2:
                        ends = {sender_home, receiver_home}
                        await join_channels(self, team, needed=ends)
                    return connected
                here = self.service_for(sender_home)
                return await change_and_settle(
                    self,
                    (sender_id, receiver_id),
                    partial(
                        here.connect, sender_id, receiver_id, channel=channel, into=into
                    ),
                )

    async def disconnect(
        self,
        sender_id: str,
        receiver_id: str,
        *,
        channel: str | None = None,
        heard_elsewhere: Collection[str] = (),
    ) -> DisconnectionResult:
        async with changing_teams(self):
            sender_home = await self._resolve_home(sender_id)
            receiver_home = await self._resolve_home(receiver_id)
            if sender_home is None:
                raise KeyError(sender_id)
            if receiver_home is None:
                raise KeyError(receiver_id)
            others = await heard_by_others(self, (sender_id, receiver_id))
            others |= set(heard_elsewhere)
            ends = (sender_id, receiver_id)
            if sender_home == receiver_home:
                here = self.service_for(sender_home)
                part = partial(
                    here.disconnect, *ends, channel=channel, heard_elsewhere=others
                )
            else:
                homes = (sender_home, receiver_home)
                part = partial(
                    cross_node_disconnect, self, *ends, *homes, channel, others
                )
            return await change_and_settle(self, ends, part)

    def _cluster_lock(self) -> asyncio.Lock:
        """Return the lock, including for lightweight test/service doubles."""
        lock = getattr(self, "_cluster_mutation_lock", None)
        if lock is None:
            lock = asyncio.Lock()
            self._cluster_mutation_lock = lock
        return lock

    # ------------------------------------------------------------------
    # Interaction
    # ------------------------------------------------------------------

    async def inject_input(
        self,
        creature_id: str,
        message: str | list[dict[str, Any]],
        *,
        source: str = "chat",
    ) -> None:
        await self._route_per_creature(
            creature_id,
            lambda svc: svc.inject_input(creature_id, message, source=source),
        )

    # ------------------------------------------------------------------
    # Per-creature control — route-by-home
    # ------------------------------------------------------------------

    async def interrupt(
        self, creature_id: str, *, send_now: bool | str = False, by_user: bool = True
    ) -> None:
        await self._route_per_creature(
            creature_id,
            lambda svc: svc.interrupt(creature_id, send_now=send_now, by_user=by_user),
        )

    async def list_jobs(self, creature_id: str) -> list[dict[str, Any]]:
        return await self._route_per_creature(
            creature_id, lambda svc: svc.list_jobs(creature_id)
        )

    async def stop_job(self, creature_id: str, job_id: str) -> bool:
        return await self._route_per_creature(
            creature_id, lambda svc: svc.stop_job(creature_id, job_id)
        )

    async def promote_job(self, creature_id: str, job_id: str) -> bool:
        return await self._route_per_creature(
            creature_id, lambda svc: svc.promote_job(creature_id, job_id)
        )

    async def job_output(
        self, creature_id: str, job_id: str, after: int | None = None
    ) -> dict[str, Any] | None:
        return await self._route_per_creature(
            creature_id, lambda svc: svc.job_output(creature_id, job_id, after)
        )

    # ------------------------------------------------------------------
    # Per-creature chat / state / mutation / wiring — all route by home.
    # ------------------------------------------------------------------

    async def chat_history(self, creature_id: str) -> dict[str, Any]:
        return await self._route_per_creature(
            creature_id, lambda svc: svc.chat_history(creature_id)
        )

    async def chat_history_page(
        self,
        creature_id: str,
        *,
        stream: str = "events",
        limit: int = 400,
        before: str | None = None,
        after: str | None = None,
        history_id: str | None = None,
        **options: Any,
    ) -> dict[str, Any]:
        async def read(svc: Any) -> dict[str, Any]:
            page = await svc.chat_history_page(
                creature_id,
                stream=stream,
                limit=limit,
                before=before,
                after=after,
                history_id=history_id,
                **options,
            )
            ahead = clock_ahead(self, svc.node_id)
            rows = [goes_on_here(row, ahead) for row in page["events"]]
            return {**page, "events": rows}

        return await self._route_per_creature(creature_id, read)

    async def chat_branches(self, creature_id: str) -> list[dict[str, Any]]:
        return await self._route_per_creature(
            creature_id, lambda svc: svc.chat_branches(creature_id)
        )

    async def regenerate(
        self,
        creature_id: str,
        *,
        turn_index: int | None = None,
        branch_view: dict[int, int] | None = None,
        request_id: str | None = None,
        target: UserMessageSelector | None = None,
        on_busy: str = "reject",
    ) -> BranchMutationResult:
        kwargs = {
            "turn_index": turn_index,
            "branch_view": branch_view,
            "request_id": request_id,
            "on_busy": on_busy,
        }
        if target is not None:
            kwargs["target"] = target
        return await self._route_per_creature(
            creature_id,
            lambda svc: svc.regenerate(creature_id, **kwargs),
        )

    async def edit_message(
        self,
        creature_id: str,
        msg_idx: int,
        content: str | list[dict[str, Any]],
        *,
        turn_index: int | None = None,
        user_position: int | None = None,
        branch_view: dict[int, int] | None = None,
        request_id: str | None = None,
        target: UserMessageSelector | None = None,
        on_busy: str = "reject",
    ) -> BranchMutationResult:
        kwargs = {
            "turn_index": turn_index,
            "user_position": user_position,
            "branch_view": branch_view,
            "request_id": request_id,
            "on_busy": on_busy,
        }
        if target is not None:
            kwargs["target"] = target
        return await self._route_per_creature(
            creature_id,
            lambda svc: svc.edit_message(creature_id, msg_idx, content, **kwargs),
        )

    async def rewind(self, creature_id: str, msg_idx: int) -> None:
        await self._route_per_creature(
            creature_id, lambda svc: svc.rewind(creature_id, msg_idx)
        )

    async def command_inventory(self, creature_id: str) -> dict[str, Any]:
        return await self._route_per_creature(
            creature_id,
            lambda svc: svc.command_inventory(creature_id),
        )

    async def execute_command(
        self,
        creature_id: str,
        command: str,
        args: dict[str, Any] | str | None = None,
        **kwargs: Any,
    ) -> dict[str, Any]:
        # The rights of the caller ride to the home worker.
        return await self._route_per_creature(
            creature_id,
            lambda svc: svc.execute_command(creature_id, command, args, **kwargs),
        )

    async def list_output_wiring(self, creature_id: str) -> list[dict[str, Any]]:
        return await self._route_per_creature(
            creature_id, lambda svc: svc.list_output_wiring(creature_id)
        )

    async def wire_output(
        self,
        creature_id: str,
        target: str | dict[str, Any],
        *,
        cluster_target: bool = False,
    ) -> dict[str, Any]:
        """Wire to a creature of the same graph or cluster.

        The home node resolves targets in its own graph; one in another graph
        of the cluster is resolved here and sent as an exact creature id.
        """
        entry = dict(target) if isinstance(target, dict) else {"to": str(target)}
        if not cluster_target:
            peer_id = await resolve_cluster_target(
                self, creature_id, str(entry.get("to", ""))
            )
            if peer_id is not None:
                entry["to"], cluster_target = peer_id, True
        return await self._route_per_creature(
            creature_id,
            lambda svc: svc.wire_output(
                creature_id, entry, cluster_target=cluster_target
            ),
        )

    async def unwire_output(self, creature_id: str, edge_id: str) -> bool:
        return await self._route_per_creature(
            creature_id, lambda svc: svc.unwire_output(creature_id, edge_id)
        )

    async def unwire_output_sink(self, creature_id: str, sink_id: str) -> bool:
        return await self._route_per_creature(
            creature_id, lambda svc: svc.unwire_output_sink(creature_id, sink_id)
        )

    async def wire_creature(
        self,
        graph_id: str,
        creature_id: str,
        channel: str,
        direction: str,
        *,
        enabled: bool = True,
        join: bool = False,
    ) -> None:
        """Wire one creature half of a channel edge on its home node.

        ``"root"`` resolves against the graph's home (the privileged
        creature lives on whichever node owns the graph) — not via the
        ``_home`` registry, which is keyed by concrete creature id.

        Cross-node lazy replication: when ``enabled`` and the named
        channel does not yet exist on the target creature's graph but
        *does* exist somewhere else in the cluster, the channel is
        replicated on the target's graph and a broadcast cross-
        subscription is installed matching the wire direction.  This
        preserves the user-named channel across worker boundaries —
        without it, the graph editor's "drag a wire from channel X to a
        creature on a different worker" gesture would 400 and fall
        back to an auto-named ``a_to_b`` channel that ignored the
        user's name.
        """
        if join and enabled:
            async with (
                changing_teams(self),
                one_name(self, creature_id, graph=graph_id),
            ):
                await wire_from_elsewhere(
                    self, graph_id, creature_id, channel, direction
                )
            return
        if not enabled:
            await self._unwire_creature(graph_id, creature_id, channel, direction)
            return
        if creature_id == "root":
            graph_id = part_there(self, graph_id)
            node_id = await self._resolve_graph_home(graph_id)
            await self._ensure_channel_replicated(node_id, graph_id, channel)
            await self.service_for(node_id).wire_creature(
                graph_id, creature_id, channel, direction
            )
            return
        # Cluster-graph rewrite: the frontend may pass the cluster's
        # primary graph_id (e.g. worker-1's graph_a) for a creature
        # that actually lives on a peer worker's engine-graph
        # (worker-2's graph_b).  Each worker's engine only knows
        # about its own graphs, so we rewrite ``graph_id`` to the
        # creature's ACTUAL home graph before crossing the wire.
        target_home = await self._resolve_home(creature_id)
        target_graph = await self._creature_graph_id(creature_id) or graph_id
        if target_home is not None:
            place = (target_home, target_graph)
            await wire_in_team(self, place, creature_id, channel, direction)
            return
        await self._route_per_creature(
            creature_id,
            lambda svc: svc.wire_creature(
                target_graph, creature_id, channel, direction
            ),
        )

    async def _unwire_creature(
        self, graph_id: str, creature_id: str, channel: str, direction: str
    ) -> None:
        """Take one edge off on the machine of the creature; the team may split."""
        async with changing_teams(self):
            if creature_id == "root":
                home = await self._resolve_graph_home(graph_id)
                ends = await members_of(self, home, graph_id)
                edge = (graph_id, creature_id, channel, direction)
                there = self.service_for(home)
                change = partial(there.wire_creature, *edge, enabled=False)
            else:
                graph_id = await self._creature_graph_id(creature_id) or graph_id
                ends = [creature_id]
                edge = (graph_id, creature_id, channel, direction)
                change = partial(
                    self._route_per_creature,
                    creature_id,
                    lambda svc: svc.wire_creature(*edge, enabled=False),
                )
            await change_and_settle(self, ends, change)

    async def _creature_graph_id(self, creature_id: str) -> str | None:
        """Thin delegator to :func:`multi_node_routing.creature_graph_id`."""
        return await creature_graph_id(self, creature_id)

    async def _ensure_channel_replicated(
        self,
        target_node: str,
        target_graph: str,
        channel: str,
        *,
        direction: str | None = None,
    ) -> None:
        """Thin delegator to :func:`multi_node_replication.ensure_channel_replicated`."""
        await ensure_channel_replicated(
            self, target_node, target_graph, channel, direction=direction
        )

    async def attach_policies(self, creature_id: str) -> list[str]:
        return await self._route_per_creature(
            creature_id, lambda svc: svc.attach_policies(creature_id)
        )

    async def session_attach_policies(self, session_id: str) -> list[str]:
        # Cluster sessions span multiple workers, and each member's worker may
        # advertise its own subset of policies (e.g. one has
        # an input module → IO, another has channels → OBSERVER). Union
        # across the cluster members that run so the UI shows the full
        # set rather than only the primary's slice. ``cluster_members_for``
        # returns ``[]`` for non-cluster graphs, where we fall back to the
        # single-home resolve.
        members = self._cluster_members_for(session_id)
        if members:
            seen: list[str] = []
            for _member, member_policies in await ask_members(
                self,
                members,
                "attach policies",
                lambda svc, sid: svc.session_attach_policies(sid),
            ):
                if isinstance(member_policies, BaseException):
                    continue
                for p in member_policies:
                    if p not in seen:
                        seen.append(p)
            return seen
        # Route to the worker that hosts the graph.  When no connected
        # worker hosts it (not-yet-known / already-gone session) there
        # are no policies to report — return empty rather than 500.
        try:
            node_id = await self._resolve_graph_home(session_id)
        except KeyError:
            return []
        return await self.service_for(node_id).session_attach_policies(session_id)

    async def runtime_graph_snapshot(self, *, now: bool = False) -> dict[str, Any]:
        """Fan-out across workers, then fold cross-linked engine graphs
        into cluster graphs so the UI sees ONE graph per logical group.

        Per-graph ``node_id`` is set by the originating remote service.
        Engine graphs that have been linked by a cross-node channel
        wire (tracked in :attr:`_cluster_links`) are merged into a
        synthesized cluster graph whose ``graph_id`` is the
        lexicographically-smallest member's id, also while that one is
        away, and whose ``members`` list carries the per-node
        engine-graph references the frontend needs to issue ops against
        the underlying engines.  Single engine graphs without any
        cross-link surface unchanged.

        Each graph is then enriched with its studio-tier session
        metadata (name / kind / created_at) via the injected lookup so
        the graph editor renders worker graphs with proper labels.

        The "Lab makes N terrariums look like 1" UX invariant: a user
        who wires a channel cross-node sees one graph, not two.

        It is for what is shown; who decides something from it says ``now``, and late
        machines are waited for.
        """
        engine_graphs, version = await runtime_graph_snapshot_fanout(self, now=now)
        clustered = self._fold_clusters(engine_graphs)

        lookup = self._runtime_graph_meta_lookup
        if lookup is not None:
            for graph in clustered:
                # The members begin with those that run: what an absent one was
                # called may have changed since.
                first, *_others = graph.get("members") or [graph]
                meta = lookup(first.get("graph_id", "")) or {}
                for key in ("kind", "created_at", "config_path"):
                    if key in meta and key not in graph:
                        graph[key] = meta[key]
                if meta.get("name"):
                    graph["name"] = meta["name"]
                elif graph.get("name") in (None, "", graph.get("graph_id")):
                    graph["name"] = leading_name(graph)
        return {"version": version, "graphs": clustered}

    def _fold_clusters(
        self, engine_graphs: list[dict[str, Any]]
    ) -> list[dict[str, Any]]:
        """Thin delegator to :func:`multi_node_cluster.fold_clusters`."""
        links = {*self._cluster_links, *self._record.links}
        return fold_clusters(engine_graphs, links)

    async def default_workdir(self, node_id: str) -> dict[str, str]:
        """Return a worker's default working-directory hints.

        Used by ``GET /api/configs/server-info?on_node=<node_id>`` to
        seed the New Creature / New Terrarium modal's "Working
        directory" field with a worker-side path rather than the host's
        ``os.getcwd()``. Routes through the ``terrarium.files``
        APP namespace ``getcwd`` verb on the named worker.

        Returns a dict with ``cwd``, ``home``, and ``platform`` keys.
        Raises ``KeyError`` if ``node_id`` is not a connected worker.
        """
        if node_id not in self.connected_nodes():
            raise KeyError(
                f"node {node_id!r} is not a connected worker; "
                "cannot query its default working directory"
            )
        body = await self._host.request(
            to_node=node_id,
            namespace="terrarium.files",
            type="getcwd",
            body={},
            timeout=10.0,
        )
        if isinstance(body, dict) and isinstance(body.get("error"), dict):
            err = body["error"]
            raise RuntimeError(
                f"worker {node_id!r} getcwd failed: "
                f"{err.get('kind')}: {err.get('message')}"
            )
        return {
            "cwd": str((body or {}).get("cwd", "")),
            "home": str((body or {}).get("home", "")),
            "platform": str((body or {}).get("platform", "")),
        }

    def chat(
        self,
        creature_id: str,
        message: str | list[dict[str, Any]],
    ) -> AsyncIterator[str]:
        return self._stream_chat(creature_id, message)

    async def _stream_chat(self, creature_id, message):
        node_id = await self._resolve_home(creature_id)
        if node_id is None:
            raise KeyError(creature_id)
        async for chunk in self.service_for(node_id).chat(creature_id, message):
            yield chunk

    def subscribe(
        self,
        filter: EventFilter | None = None,
    ) -> AsyncIterator[EngineEvent]:
        return self._stream_subscribe(filter)

    async def _stream_subscribe(self, filter):
        """Thin delegator to :func:`multi_node_routing.stream_subscribe`."""
        async for ev in stream_subscribe(self, filter):
            yield ev

    # ------------------------------------------------------------------
    # Internal: home resolution
    # ------------------------------------------------------------------

    async def _resolve_home(self, creature_id: str) -> str | None:
        """Thin delegator to :func:`multi_node_routing.resolve_home`."""
        return await resolve_home(self, creature_id)

    async def _route_per_creature(self, creature_id: str, fn):
        """Thin delegator to :func:`multi_node_routing.route_per_creature`."""
        return await route_per_creature(self, creature_id, fn)

    async def _resolve_graph_home(self, graph_id: str) -> str:
        """Thin delegator to :func:`multi_node_routing.resolve_graph_home`."""
        return await resolve_graph_home(self, graph_id)

    def _cluster_members_for(self, graph_id: str) -> list[tuple[str, str]]:
        """Thin delegator to :func:`multi_node_channels.cluster_members_for`."""
        return _cluster_members_for_fn(self, graph_id)


__all__ = [
    "CrossNodeNotSupportedError",
    "MultiNodeTerrariumService",
    "HOST_NODE",
]
