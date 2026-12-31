"""TerrariumService — runtime abstraction Studio depends on.

The :class:`TerrariumService` Protocol captures every operation Studio
performs on a terrarium runtime. Three implementations:

- :class:`LocalTerrariumService` — direct in-process calls on a
  :class:`~kohakuterrarium.terrarium.engine.engine.Terrarium`. Used in
  single-host deployments. Zero serialization, zero envelope overhead.
- :class:`~kohakuterrarium.terrarium.service.remote.RemoteTerrariumService`
  — Lab APP-backed proxy. Same Protocol surface; method calls translate
  to APP envelopes against the ``terrarium.runtime`` namespace on a
  target node.
- :class:`~kohakuterrarium.terrarium.multi_node.service.MultiNodeTerrariumService`
  — composite for ``lab-host`` mode: one local engine plus N remote
  workers, with a ``creature_id → home_node`` registry that routes
  per-creature ops and fans out global reads.

API routes that need cluster-wide visibility take the service via
``Depends(get_service)``. Routes that still call ``engine.*`` directly
(``as_engine(service)``) operate on the host's local engine only.

DTOs vs live objects:

- :class:`CreatureInfo` is a frozen, msgpack-serializable snapshot of
  a creature's identity + topology binding. Used for cross-process
  transit and for code that only needs identity/topology data.
- The :attr:`LocalTerrariumService.engine` escape hatch returns the live
  :class:`~kohakuterrarium.terrarium.engine.engine.Terrarium` for rare local callers
  that need access not exposed by the Protocol.
"""

import uuid
from collections.abc import AsyncIterator, Collection, Mapping
from contextlib import aclosing, suppress
from typing import Any, Protocol, runtime_checkable

from kohakuterrarium.core.channel import ChannelMessage as _ChannelMessage
from kohakuterrarium.core.hands import hands_of
from kohakuterrarium.core.jobs.job import in_background, running_jobs
from kohakuterrarium.errors import KTError
from kohakuterrarium.session.history.raw import UserMessageSelector
from kohakuterrarium.terrarium.attention.hearers import tell_listeners
from kohakuterrarium.terrarium.attention.outside import OUTSIDE
from kohakuterrarium.terrarium.attention.stamp import OPEN
from kohakuterrarium.terrarium.creature.status_read import status_read
from kohakuterrarium.terrarium.creature.naming import record_key
from kohakuterrarium.terrarium.drive.service.service import DriveServiceMixin
from kohakuterrarium.terrarium.drive.service.protocol import DriveServiceProtocol
from kohakuterrarium.terrarium.service.local_command import LocalCommandServiceMixin
from kohakuterrarium.terrarium.service.node.calls import (
    LocalNodeCallsMixin,
    NodeCallsProtocol,
)
from kohakuterrarium.terrarium.service.subagent import (
    LocalSubagentServiceMixin,
    SubagentServiceProtocol,
)
from kohakuterrarium.terrarium.service.dto import (
    BranchMutationResult,
    CreatureInfo,
    SentToChannel,
    _channel_message_to_dict,
    recorded_channel_message,
    completed_branch_result as _completed_branch_result,
    creature_to_info,
)
from kohakuterrarium.terrarium.channels.answers import add_answers
from kohakuterrarium.terrarium.channels.channels import send_and_confirm
from kohakuterrarium.terrarium.channels.lifecycle import (
    unwire_creature as _unwire_creature,
)
from kohakuterrarium.terrarium.creature.changes import (
    agent_workspace_changes,
    agent_workspace_diff,
)
from kohakuterrarium.core.memory.as_user import (
    agent_patch_scratchpad as _agent_patch_scratchpad,
    agent_scratchpad as _agent_scratchpad,
)
from kohakuterrarium.terrarium.creature.modules import (
    agent_get_module_options as _agent_get_module_options,
    agent_get_native_tool_options as _agent_get_native_tool_options,
    agent_list_modules as _agent_list_modules,
    agent_list_plugins as _agent_list_plugins,
    agent_native_tool_inventory as _agent_native_tool_inventory,
    agent_set_module_options as _agent_set_module_options,
    agent_set_native_tool_options as _agent_set_native_tool_options,
    agent_toggle_module as _agent_toggle_module,
    agent_toggle_plugin as _agent_toggle_plugin,
)
from kohakuterrarium.terrarium.creature.ops import (
    agent_env as _agent_env,
    agent_job_output as _agent_job_output,
    agent_set_working_dir as _agent_set_working_dir,
    agent_system_prompt as _agent_system_prompt,
    agent_triggers as _agent_triggers,
    agent_working_dir as _agent_working_dir,
    attach_policies_for as _attach_policies_for,
    build_runtime_graph_snapshot_for as _build_runtime_graph_snapshot_for,
    chat_branches_for as _chat_branches_for,
    chat_history_for as _chat_history_for,
    member_to_wire as _member_to_wire,
    normalize_command_args,
    session_attach_policies_for as _session_attach_policies_for,
    wire_creature_on_engine as _wire_creature_on_engine,
)
from kohakuterrarium.terrarium.service.history import (
    HistoryServiceProtocol,
    LocalHistoryServiceMixin,
)
from kohakuterrarium.terrarium.service.guests import (
    GuestServiceProtocol,
    LocalGuestServiceMixin,
)
from kohakuterrarium.terrarium.service.open_folders import OpenFolders
from kohakuterrarium.terrarium.service.pearls import (
    LocalPearlServiceMixin,
    PearlServiceProtocol,
)
from kohakuterrarium.terrarium.session.reading import readable_store
from kohakuterrarium.terrarium.engine.engine import Terrarium
from kohakuterrarium.terrarium.events import (
    ConnectionResult,
    DisconnectionResult,
    EngineEvent,
    EventFilter,
)
from kohakuterrarium.terrarium.graph.identity import resolve_local_graph_target
from kohakuterrarium.terrarium.graph.topology import (
    ChannelInfo,
    GraphTopology,
    TopologyDelta,
)
from kohakuterrarium.utils.file.look import one_look
from kohakuterrarium.utils.wording.language import DEFAULT

_normalize_command_args = normalize_command_args


@runtime_checkable
class TerrariumService(
    HistoryServiceProtocol,
    PearlServiceProtocol,
    GuestServiceProtocol,
    DriveServiceProtocol,
    SubagentServiceProtocol,
    NodeCallsProtocol,
    Protocol,
):
    """Operations Studio needs from a terrarium runtime.

    Method semantics match the underlying
    :class:`~kohakuterrarium.terrarium.engine.engine.Terrarium` engine
    exactly; an implementation that diverges from engine behavior is
    a bug. The Drive surface comes from ``DriveServiceProtocol``.
    """

    @property
    def node_id(self) -> str:
        """Identifier of the node this service represents.

        Single-host deployments use ``"_host"`` (the Lab convention).
        Multi-node deployments use the assigned Lab client id.
        """
        ...

    # ------------------------------------------------------------------
    # Topology / status reads (sync data, async signature for uniformity
    # with the Remote impl that goes over the wire)
    # ------------------------------------------------------------------

    async def list_creatures(self) -> tuple[CreatureInfo, ...]: ...

    async def get_creature_info(self, creature_id: str) -> CreatureInfo | None: ...

    async def list_graphs(self) -> tuple[GraphTopology, ...]: ...

    async def get_graph(self, graph_id: str) -> GraphTopology | None: ...

    async def list_channels(self, graph_id: str) -> tuple[ChannelInfo, ...]: ...

    async def creature_status(self, creature_id: str) -> dict[str, Any] | None: ...

    async def status_snapshot(self) -> dict[str, Any]:
        """Engine-wide rolled-up status (matches ``Terrarium.status()`` with no args)."""
        ...

    # === Lifecycle ===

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
        on_node: str = "_host",
        name: str | None = None,
        enroll: bool = False,
    ) -> CreatureInfo:
        """Add a creature.

        ``is_privileged`` None makes a creature without a parent privileged.
        ``name`` is the spawn-time display-name override (the name the
        user typed); when set, the spawned creature carries it instead
        of the config file's own ``name`` — on any node.

        ``on_node`` (default ``"_host"``) is honored only by
        :class:`MultiNodeTerrariumService` — local and remote services
        accept it and verify it matches their own ``node_id``,
        raising ``ValueError`` on mismatch so misrouting surfaces loudly.

        ``enroll`` puts every member of the target graph into one
        session member group.
        """
        ...

    async def remove_creature(
        self, creature_id: str, *, subtree: bool = False
    ) -> list[dict[str, str]]:
        """Remove a creature, with ``subtree`` also everything below it.

        Returns the ``name`` and ``machine`` of each one that goes only when its
        machine, which cannot be reached now, is back.
        """
        ...

    async def set_spawn_budget(
        self, creature_id: str, **limits: int | float | str
    ) -> None: ...

    async def start_creature(self, creature_id: str) -> None: ...

    async def stop_creature(self, creature_id: str) -> list[dict[str, str]]:
        """Stop a creature in place; returns it as :meth:`remove_creature` does when
        its machine stops it later."""
        ...

    async def shutdown(self) -> None: ...

    # === Channels ===

    async def add_channel(
        self,
        graph_id: str,
        name: str,
        description: str = "",
    ) -> ChannelInfo: ...

    async def update_channel(
        self,
        graph_id: str,
        name: str,
        *,
        description: str | None = None,
        closed: bool | None = None,
        attention: dict[str, Any] | None = None,
    ) -> ChannelInfo: ...

    async def remove_channel(self, graph_id: str, name: str) -> TopologyDelta: ...

    async def rename_channel(
        self, graph_id: str, old: str, new: str, *, team: Collection[str] = ()
    ) -> str:
        """Rename a channel; ``team`` are the graphs of its team on all machines."""
        ...

    async def channel_history(
        self,
        graph_id: str,
        name: str,
        *,
        limit: int | None = None,
        recorded: bool = False,
    ) -> list[dict[str, Any]]:
        """Return the message log for a channel.

        Each entry is a plain dict suitable for HTTP serialization:
        ``{message_id, sender, sender_id, content, reply_to, quote, ts,
        timestamp}``.  It holds the latest messages of this run; with
        ``recorded`` all that the session has, and ``answered_by`` for who
        answered one in their own chat.  Returns
        ``[]`` when the channel exists but has never received a message.
        Raises ``KeyError`` when the graph or channel is unknown.  In
        multi-node mode the call routes to the graph's home worker so the
        history reflects the channel object that actually lives there.
        """
        ...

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
        """Send a message into a channel; the answer names the machines without it.

        ``message_id`` is the id it shall have: one that comes again counts once.
        ``reply_to`` is the id of the message it answers. ``sender_id`` is that of a
        sender from outside the graph, and ``outside`` has whom of those a message of
        the user calls, name by id (:mod:`kohakuterrarium.terrarium.attention.outside`).

        Routes to the graph's home node so lab-host mode can deliver to
        a worker-hosted channel.  Raises ``KeyError`` when the graph is
        unknown to any node; ``ValueError`` when the channel is missing
        from the graph.
        """
        ...

    async def connect(
        self,
        sender_id: str,
        receiver_id: str,
        *,
        channel: str | None = None,
        into: str | None = None,
    ) -> ConnectionResult: ...

    async def disconnect(
        self,
        sender_id: str,
        receiver_id: str,
        *,
        channel: str | None = None,
        heard_elsewhere: Collection[str] = (),
    ) -> DisconnectionResult:
        """Have the receiver no longer hear the sender.

        ``heard_elsewhere`` are channels that creatures on other machines listen to.
        """
        ...

    # === Interaction ===

    async def inject_input(
        self,
        creature_id: str,
        message: str | list[dict[str, Any]],
        *,
        source: str = "chat",
    ) -> None: ...

    def chat(
        self,
        creature_id: str,
        message: str | list[dict[str, Any]],
    ) -> AsyncIterator[str]:
        """Inject ``message`` and stream the agent's text response."""
        ...

    # === Per-creature control ===

    async def interrupt(
        self, creature_id: str, *, send_now: bool | str = False, by_user: bool = True
    ) -> None:
        """Interrupt the creature's current controller turn.

        ``send_now`` makes way for a message of the user, as its pending id for that
        one alone while the others go on waiting; the creature is told
        which requests that cut off. Without it the turn is only stopped, and its
        conversation says that the user did it, unless not ``by_user``.

        Cancels every direct (non-promoted) job; promoted/background
        jobs keep running. Idempotent — a no-op if nothing is in
        flight. Routes by ``_home`` in multi-node mode.
        """
        ...

    async def list_jobs(self, creature_id: str) -> list[dict[str, Any]]:
        """Return the creature's running tool + sub-agent jobs."""
        ...

    async def stop_job(self, creature_id: str, job_id: str) -> bool:
        """Cancel one running tool / sub-agent job. Returns ``True`` on hit."""
        ...

    async def promote_job(self, creature_id: str, job_id: str) -> bool:
        """Promote a running direct job to background. Returns ``True`` on hit."""
        ...

    async def job_output(
        self, creature_id: str, job_id: str, after: int | None = None
    ) -> dict[str, Any] | None:
        """What a running or finished job has written from byte ``after`` on (None: its last
        lines), as ``core.jobs.output.job_output`` gives it. None for an unknown job."""
        ...

    # === Per-creature chat ops (route-by-home) ===

    async def chat_history(self, creature_id: str) -> dict[str, Any]:
        """Return conversation snapshot + event log for replay."""
        ...

    async def chat_branches(self, creature_id: str) -> list[dict[str, Any]]:
        """Return per-turn branch metadata for the chat tree."""
        ...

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
        """Regenerate an assistant response (whole tail by default).

        ``turn_index`` opens a new branch under a specific turn instead
        of regenerating the tail.  ``branch_view`` lets the caller
        retry on a non-latest branch.  Mirrors
        ``Agent.regenerate_last_response``.
        """
        ...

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
        """Edit the user message at ``msg_idx`` and re-run from there."""
        ...

    async def rewind(self, creature_id: str, msg_idx: int) -> None:
        """Drop messages from ``msg_idx`` onward without re-running."""
        ...

    # === Per-creature state ops (route-by-home) ===

    async def get_scratchpad(self, creature_id: str) -> dict[str, str]: ...

    async def patch_scratchpad(
        self,
        creature_id: str,
        updates: dict[str, str | None],
    ) -> dict[str, str]: ...

    async def list_triggers(self, creature_id: str) -> list[dict[str, Any]]: ...

    async def get_env(self, creature_id: str) -> dict[str, Any]: ...

    async def get_system_prompt(self, creature_id: str) -> dict[str, str]: ...

    async def get_working_dir(self, creature_id: str) -> str: ...

    async def set_working_dir(self, creature_id: str, new_path: str) -> str: ...

    async def workspace_changes(
        self, creature_id: str, root: str | None = None
    ) -> dict[str, Any]: ...

    async def workspace_diff(
        self,
        creature_id: str,
        path: str,
        *,
        old_path: str | None = None,
        root: str | None = None,
        context: int = 3,
    ) -> dict[str, Any]: ...

    async def native_tool_inventory(self, creature_id: str) -> list[dict[str, Any]]: ...

    async def get_native_tool_options(
        self, creature_id: str
    ) -> dict[str, dict[str, Any]]: ...

    async def set_native_tool_options(
        self,
        creature_id: str,
        tool: str,
        values: dict[str, Any],
    ) -> dict[str, Any]: ...

    # === Per-creature mutation ops (route-by-home) ===

    async def switch_model(self, creature_id: str, model: str) -> str: ...

    async def list_plugins(self, creature_id: str) -> list[dict[str, Any]]: ...

    async def toggle_plugin(
        self,
        creature_id: str,
        plugin_name: str,
        enabled: bool,
        *,
        by_hand: bool = True,
    ) -> dict[str, Any]: ...

    # Module catalog (plugin / native_tool / future MCP) — uses a
    # studio-tier registry on the worker side (the adapter imports
    # ``studio.sessions.creature_modules`` directly since the laboratory
    # tier is unmanaged).  Protocol stays clean: callers see typed
    # methods; the wire dispatches a single ``creature_op`` shape.

    async def list_modules(self, creature_id: str) -> list[dict[str, Any]]: ...

    async def get_module_options(
        self,
        creature_id: str,
        module_type: str,
        module_name: str,
    ) -> dict[str, Any]: ...

    async def set_module_options(
        self,
        creature_id: str,
        module_type: str,
        module_name: str,
        values: dict[str, Any],
    ) -> dict[str, Any]: ...

    async def toggle_module(
        self,
        creature_id: str,
        module_type: str,
        module_name: str,
        enabled: bool | None = None,
    ) -> dict[str, Any]: ...

    async def command_inventory(self, creature_id: str) -> dict[str, Any]: ...

    async def execute_command(
        self,
        creature_id: str,
        command: str,
        args: str | dict[str, Any] | None = None,
        *,
        principal: str = "user:local",
        is_operator: bool = False,
        folders: OpenFolders | None = None,
        language: str = DEFAULT,
        typed: str = "",
    ) -> dict[str, Any]: ...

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
        """Toggle a single creature's listen / send edge on a channel.

        ``join`` first makes the creature's session part of ``graph_id`` when it is
        in another one.

        Per-side primitive used by cross-node connect — each node
        wires its own creature half of the topology.  Routes by
        creature home; the creature MUST already exist on the node.
        """
        ...

    # === Per-creature wiring (route-by-home) ===

    async def list_output_wiring(self, creature_id: str) -> list[dict[str, Any]]: ...

    async def wire_output(
        self,
        creature_id: str,
        target: str | dict[str, Any],
        *,
        cluster_target: bool = False,
    ) -> dict[str, Any]:
        """Add an output edge to a creature of the caller's graph.

        ``cluster_target`` marks a target the host already resolved to a
        creature id in another graph of the same cluster.
        """
        ...

    async def unwire_output(self, creature_id: str, edge_id: str) -> bool: ...

    async def unwire_output_sink(self, creature_id: str, sink_id: str) -> bool: ...

    # === Attach policies (route-by-home / route-by-graph-home) ===

    async def attach_policies(self, creature_id: str) -> list[str]: ...

    async def session_attach_policies(self, session_id: str) -> list[str]: ...

    # === Cluster aggregation (multi-node fan-out) ===

    async def runtime_graph_snapshot(self) -> dict[str, Any]:
        """Normalized per-graph snapshot, suitable for the graph editor.

        :class:`MultiNodeTerrariumService` fans out across nodes and
        annotates each graph with its ``node_id``.  Local services
        return a single-node snapshot tagged with their ``node_id``.
        """
        ...

    # === Events ===

    def subscribe(
        self,
        filter: EventFilter | None = None,
    ) -> AsyncIterator[EngineEvent]: ...


# How many of the last messages of a channel can be one that is sent again.
RECENT = 200


async def _has_message(store: Any, channel: Any, message_id: str) -> bool:
    """Whether a message was sent in ``channel`` already, also by an earlier process that
    wrote the session of ``store``."""
    if any(one.message_id == message_id for one in channel.history):
        return True
    if store is None or store.closed:
        return False
    rows, _, _ = await store.run(store.read_channel_messages, channel.name, RECENT)
    return any(one.get("message_id") == message_id for one in rows)


class LocalTerrariumService(
    LocalNodeCallsMixin,
    LocalHistoryServiceMixin,
    LocalPearlServiceMixin,
    LocalGuestServiceMixin,
    LocalCommandServiceMixin,
    LocalSubagentServiceMixin,
    DriveServiceMixin,
):
    """Direct in-process implementation backed by a :class:`Terrarium`.

    Every method delegates to the underlying engine with at most a
    DTO conversion at the boundary. Behavior is identical to calling
    the engine directly; this class exists purely so Studio depends
    on a stable interface that has both a local and a (future)
    remote implementation.

    Single-host deployments instantiate this service with the
    engine; Studio sees the same operations whether Lab is involved
    or not.

    Attributes:
        node_id: ``"_host"`` for single-host deployments.
        engine: The underlying live :class:`Terrarium`. **Local-only
            escape hatch.** Code that touches ``engine`` directly is
            bound to single-host mode and won't work behind Lab.
            Avoid in new code; prefer the Protocol surface.
    """

    def __init__(self, engine: Terrarium, *, node_id: str = "_host") -> None:
        self._engine = engine
        self._node_id = node_id

    @property
    def node_id(self) -> str:
        return self._node_id

    @property
    def engine(self) -> Terrarium:
        """The underlying engine. Local-only escape hatch."""
        return self._engine

    # === Topology / status reads ===

    async def list_creatures(self) -> tuple[CreatureInfo, ...]:
        async with status_read(self._engine.list_creatures()):
            return tuple(creature_to_info(c) for c in self._engine.list_creatures())

    async def get_creature_info(self, creature_id: str) -> CreatureInfo | None:
        try:
            creature = self._engine.get_creature(creature_id)
        except KeyError:
            return None
        async with status_read([creature]):
            return creature_to_info(creature)

    async def list_graphs(self) -> tuple[GraphTopology, ...]:
        return tuple(self._engine.list_graphs())

    async def get_graph(self, graph_id: str) -> GraphTopology | None:
        try:
            return self._engine.get_graph(graph_id)
        except KeyError:
            return None

    async def list_channels(self, graph_id: str) -> tuple[ChannelInfo, ...]:
        try:
            graph = self._engine.get_graph(graph_id)
        except KeyError:
            return ()
        return tuple(graph.channels.values())

    async def creature_status(self, creature_id: str) -> dict[str, Any] | None:
        try:
            async with status_read([self._engine.get_creature(creature_id)]):
                return self._engine.status(creature_id)
        except KeyError:
            return None

    async def status_snapshot(self) -> dict[str, Any]:
        async with status_read(self._engine.list_creatures()):
            return self._engine.status()

    # === Lifecycle ===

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
        on_node: str = "_host",
        name: str | None = None,
        enroll: bool = False,
        works_at: str | None = None,
        package_tools_here: bool | None = None,
    ) -> CreatureInfo:
        if on_node != self._node_id:
            raise ValueError(
                f"on_node={on_node!r} mismatches LocalTerrariumService "
                f"node_id={self._node_id!r}; caller must route through "
                "MultiNodeTerrariumService for multi-node spawns"
            )
        creature = await self._engine.add_creature(
            config,
            graph=graph_id,
            creature_id=creature_id,
            llm=llm,
            pwd=pwd,
            works_at=works_at,
            package_tools_here=package_tools_here,
            start=start,
            is_privileged=is_privileged,
            parent_creature_id=parent_creature_id,
            name=name,
            io="hosted",
        )
        if enroll:
            await self._engine.enroll_members(creature.graph_id)
        async with status_read([creature]):
            return creature_to_info(creature)

    async def remove_creature(
        self, creature_id: str, *, subtree: bool = False
    ) -> list[dict[str, str]]:
        await self._engine.remove_creature(creature_id, subtree=subtree)
        return []

    async def set_spawn_budget(
        self, creature_id: str, **limits: int | float | str
    ) -> None:
        await self._engine.set_spawn_budget(creature_id, **limits)

    async def start_creature(self, creature_id: str) -> None:
        await self._engine.start(creature_id)
        await tell_listeners(self._engine)

    async def stop_creature(self, creature_id: str) -> list[dict[str, str]]:
        await self._engine.stop(creature_id)
        return []

    async def shutdown(self) -> None:
        await self._engine.shutdown()

    # === Channels ===

    async def add_channel(
        self,
        graph_id: str,
        name: str,
        description: str = "",
    ) -> ChannelInfo:
        return await self._engine.add_channel(graph_id, name, description)

    async def update_channel(
        self,
        graph_id: str,
        name: str,
        *,
        description: str | None = None,
        closed: bool | None = None,
        attention: dict[str, Any] | None = None,
    ) -> ChannelInfo:
        return await self._engine.update_channel(
            graph_id,
            name,
            description=description,
            closed=closed,
            attention=attention,
        )

    async def remove_channel(self, graph_id: str, name: str) -> TopologyDelta:
        return await self._engine.remove_channel(graph_id, name)

    async def rename_channel(
        self, graph_id: str, old: str, new: str, *, team: Collection[str] = ()
    ) -> str:
        return await self._engine.rename_channel(graph_id, old, new, team=team)

    async def channel_history(
        self,
        graph_id: str,
        name: str,
        *,
        limit: int | None = None,
        recorded: bool = False,
    ) -> list[dict[str, Any]]:
        env = self._engine._environments.get(graph_id)
        if env is None:
            raise KeyError(f"graph {graph_id!r} not found")
        ch = env.shared_channels.get(name)
        if ch is None:
            raise KeyError(f"channel {name!r} not in graph {graph_id!r}")
        store = readable_store(self._engine, graph_id) if recorded else None
        if store is not None:
            rows = await store.run(
                lambda: store.with_decisions(store.get_channel_messages(name))
            )
            messages = [recorded_channel_message(name, row) for row in rows]
            await add_answers(self._engine, graph_id, store, messages)
        else:
            messages = [_channel_message_to_dict(m) for m in ch.history]
        if limit is not None and limit >= 0:
            messages = messages[-limit:]
        return messages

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
        # What is sent while the session is being resumed is recorded nowhere.
        await self._engine._restoring_stores.until_over(graph_id)
        env = self._engine._environments.get(graph_id)
        if env is None:
            raise KeyError(f"graph {graph_id!r} not found")
        ch = env.shared_channels.get(name)
        if ch is None:
            available = env.shared_channels.list_channels()
            raise ValueError(f"Channel {name!r} not found. Available: {available}")
        store = self._engine._session_stores.get(graph_id)
        if message_id and await _has_message(store, ch, message_id):
            sent = SentToChannel(message_id)
        else:
            msg = _ChannelMessage(
                sender=sender,
                content=content,
                reply_to=reply_to,
                sender_id=sender_id,
                attention={OUTSIDE: dict(outside), OPEN: True} if outside else None,
            )
            if message_id:
                msg.message_id = message_id
            sent = await send_and_confirm(ch, msg)
        if store is not None and not store.closed:
            # Told as sent once it outlasts a power cut.
            await store.run(store.secure)
        return sent

    async def connect(
        self,
        sender_id: str,
        receiver_id: str,
        *,
        channel: str | None = None,
        into: str | None = None,
    ) -> ConnectionResult:
        done = await self._engine.connect(
            sender_id, receiver_id, channel=channel, into=into
        )
        await tell_listeners(self._engine)
        return done

    async def disconnect(
        self,
        sender_id: str,
        receiver_id: str,
        *,
        channel: str | None = None,
        heard_elsewhere: Collection[str] = (),
    ) -> DisconnectionResult:
        done = await self._engine.disconnect(
            sender_id, receiver_id, channel=channel, heard_elsewhere=heard_elsewhere
        )
        await tell_listeners(self._engine)
        return done

    # === Interaction ===

    async def inject_input(
        self,
        creature_id: str,
        message: str | list[dict[str, Any]],
        *,
        source: str = "chat",
    ) -> None:
        creature = self._engine.get_creature(creature_id)
        await self._engine.wake(creature)
        await creature.inject_input(message, source=source)

    def chat(
        self,
        creature_id: str,
        message: str | list[dict[str, Any]],
    ) -> AsyncIterator[str]:
        # Resolving the creature is sync so an unknown id raises at call time.
        creature = self._engine.get_creature(creature_id)
        return self._wake_and_chat(creature, message)

    async def _wake_and_chat(
        self, creature: Any, message: str | list[dict[str, Any]]
    ) -> AsyncIterator[str]:
        """Start a stopped creature, then stream its reply to ``message``."""
        await self._engine.wake(creature)
        async with aclosing(creature.chat(message)) as stream:
            async for chunk in stream:
                yield chunk

    # === Per-creature control ===

    async def interrupt(
        self, creature_id: str, *, send_now: bool | str = False, by_user: bool = True
    ) -> None:
        agent = self._engine.get_creature(creature_id).agent
        await agent.interrupt_and_wait(send_now=send_now, by_user=by_user)

    async def list_jobs(self, creature_id: str) -> list[dict[str, Any]]:
        agent = self._engine.get_creature(creature_id).agent
        return [
            {**job.to_dict(), "background": in_background(agent, job.job_id)}
            for job in running_jobs(agent)
        ]

    async def stop_job(self, creature_id: str, job_id: str) -> bool:
        agent = self._engine.get_creature(creature_id).agent
        if agent.stop_awaited_call(job_id):
            return True
        if await agent.executor.cancel(job_id):
            return True
        return await agent.subagent_manager.cancel(job_id)

    async def promote_job(self, creature_id: str, job_id: str) -> bool:
        agent = self._engine.get_creature(creature_id).agent
        return bool(agent._promote_handle(job_id))

    async def job_output(
        self, creature_id: str, job_id: str, after: int | None = None
    ) -> dict[str, Any] | None:
        agent = self._engine.get_creature(creature_id).agent
        return await _agent_job_output(agent, job_id, after)

    # ------------------------------------------------------------------
    # Per-creature ops — delegate to ``terrarium.creature_ops``.
    # That module lives in the same tier so no studio import is needed.
    # ------------------------------------------------------------------

    def _agent(self, creature_id: str):
        return self._engine.get_creature(creature_id).agent

    async def chat_history(self, creature_id: str) -> dict[str, Any]:
        return _chat_history_for(self._engine, creature_id)

    async def chat_event(self, creature_id: str, event_id: int) -> dict[str, Any]:
        """Fetch one persisted event (lazy full-output companion of history)."""
        creature = self._engine.get_creature(creature_id)
        agent = creature.agent
        store = getattr(agent, "session_store", None)
        if store is None:
            store = readable_store(self._engine, creature.graph_id)
        if store is None:
            raise KeyError(creature_id)
        evt = await store.run(store.get_event_by_id, record_key(creature), event_id)
        if evt is None:
            raise KeyError(f"event {event_id} not found")
        return {"event": evt, "creature_id": creature_id}

    async def chat_branches(self, creature_id: str) -> list[dict[str, Any]]:
        return await _chat_branches_for(self._engine, creature_id)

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
        agent = self._agent(creature_id)
        await self._engine.wake_for_rerun(creature_id)
        request_id = request_id or uuid.uuid4().hex
        kwargs = {
            "turn_index": turn_index,
            "branch_view": branch_view,
            "request_id": request_id,
            "on_busy": on_busy,
        }
        if target is not None:
            kwargs["target"] = target
        await agent.regenerate_last_response(**kwargs)
        return _completed_branch_result(agent, request_id)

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
        agent = self._agent(creature_id)
        await self._engine.wake_for_rerun(creature_id)
        request_id = request_id or uuid.uuid4().hex
        kwargs = {
            "turn_index": turn_index,
            "user_position": user_position,
            "branch_view": branch_view,
            "request_id": request_id,
            "on_busy": on_busy,
        }
        if target is not None:
            kwargs["target"] = target
        ok = await agent.edit_and_rerun(msg_idx, content, **kwargs)
        if not ok:
            raise ValueError(f"message {msg_idx} cannot be edited")
        return _completed_branch_result(agent, request_id)

    async def rewind(self, creature_id: str, msg_idx: int) -> None:
        await self._agent(creature_id).rewind_to(msg_idx)

    async def get_scratchpad(self, creature_id: str) -> dict[str, str]:
        return _agent_scratchpad(self._agent(creature_id))

    async def patch_scratchpad(
        self,
        creature_id: str,
        updates: dict[str, str | None],
    ) -> dict[str, str]:
        return _agent_patch_scratchpad(self._agent(creature_id), updates)

    async def list_triggers(self, creature_id: str) -> list[dict[str, Any]]:
        return _agent_triggers(self._agent(creature_id))

    async def get_env(self, creature_id: str) -> dict[str, Any]:
        agent = self._agent(creature_id)
        found = _agent_env(agent)
        if (hands := hands_of(agent)) is not None:
            # Never that of this computer in its place.
            found["env"] = {}
            with suppress(KTError):
                found["env"] = await hands.environment()
        return found

    async def get_system_prompt(self, creature_id: str) -> dict[str, str]:
        return _agent_system_prompt(self._agent(creature_id))

    async def get_working_dir(self, creature_id: str) -> str:
        agent = self._agent(creature_id)
        if hands_of(agent) is not None:
            return agent.told_folder
        return _agent_working_dir(agent)

    async def set_working_dir(self, creature_id: str, new_path: str) -> str:
        creature = self._engine.get_creature(creature_id)
        if (hands := hands_of(creature.agent)) is not None:
            there = await hands.resolved(new_path)
            await creature.agent.work_at(hands.place.at(there).written)
            await self._engine.checkpoint_graph(creature.graph_id)
            return there
        applied = _agent_set_working_dir(creature.agent, new_path)
        creature.build_pwd = applied
        await self._engine.checkpoint_graph(creature.graph_id)
        return applied

    async def workspace_changes(
        self, creature_id: str, root: str | None = None
    ) -> dict[str, Any]:
        return await agent_workspace_changes(self._agent(creature_id), root)

    async def workspace_diff(
        self,
        creature_id: str,
        path: str,
        *,
        old_path: str | None = None,
        root: str | None = None,
        context: int = 3,
    ) -> dict[str, Any]:
        return await agent_workspace_diff(
            self._agent(creature_id),
            path,
            old_path=old_path,
            root=root,
            context=context,
        )

    async def native_tool_inventory(self, creature_id: str) -> list[dict[str, Any]]:
        return _agent_native_tool_inventory(self._agent(creature_id))

    async def get_native_tool_options(
        self, creature_id: str
    ) -> dict[str, dict[str, Any]]:
        return _agent_get_native_tool_options(self._agent(creature_id))

    async def set_native_tool_options(
        self,
        creature_id: str,
        tool: str,
        values: dict[str, Any],
    ) -> dict[str, Any]:
        return _agent_set_native_tool_options(self._agent(creature_id), tool, values)

    async def switch_model(self, creature_id: str, model: str) -> str:
        agent = self._agent(creature_id)
        switch = getattr(agent, "switch_model", None)
        if callable(switch):
            return switch(model)
        agent.config.model = model
        return model

    async def list_plugins(self, creature_id: str) -> list[dict[str, Any]]:
        return _agent_list_plugins(self._agent(creature_id))

    async def toggle_plugin(
        self,
        creature_id: str,
        plugin_name: str,
        enabled: bool,
        *,
        by_hand: bool = True,
    ) -> dict[str, Any]:
        result = await _agent_toggle_plugin(
            self._agent(creature_id), plugin_name, enabled, by_hand=by_hand
        )
        return {"plugin": result["name"], "enabled": result["enabled"]}

    # ------------------------------------------------------------------
    # Module catalog + command execution — pure agent-touch via
    # ``creature_ops``.  Same routing pattern as the per-creature ops.
    # ------------------------------------------------------------------

    async def list_modules(self, creature_id: str) -> list[dict[str, Any]]:
        agent = self._agent(creature_id)
        if (learn := getattr(agent, "learn_mcp_servers", None)) is not None:
            await learn()
        return _agent_list_modules(agent)

    async def get_module_options(
        self,
        creature_id: str,
        module_type: str,
        module_name: str,
    ) -> dict[str, Any]:
        return _agent_get_module_options(
            self._agent(creature_id), module_type, module_name
        )

    async def set_module_options(
        self,
        creature_id: str,
        module_type: str,
        module_name: str,
        values: dict[str, Any],
    ) -> dict[str, Any]:
        return _agent_set_module_options(
            self._agent(creature_id), module_type, module_name, values
        )

    async def toggle_module(
        self,
        creature_id: str,
        module_type: str,
        module_name: str,
        enabled: bool | None = None,
    ) -> dict[str, Any]:
        return await _agent_toggle_module(
            self._agent(creature_id), module_type, module_name, enabled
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
        if not enabled:
            edge = (channel, direction)
            member = _member_to_wire(self._engine, graph_id, creature_id, *edge)
            await _unwire_creature(self._engine, member.creature_id, *edge)
            await tell_listeners(self._engine)
            return
        if join:
            graph_id = await self._engine.join_channel_graph(
                creature_id, graph_id, channel
            )
        _wire_creature_on_engine(
            self._engine, graph_id, creature_id, channel, direction
        )
        await self._engine.checkpoint_graph(graph_id)
        await tell_listeners(self._engine)

    async def list_output_wiring(self, creature_id: str) -> list[dict[str, Any]]:
        try:
            edges = self._engine.list_output_wiring(creature_id)
        except Exception:
            edges = []
        return [dict(e) for e in edges]

    async def wire_output(
        self,
        creature_id: str,
        target: str | dict[str, Any],
        *,
        cluster_target: bool = False,
    ) -> dict[str, Any]:
        if isinstance(target, dict):
            target_name = str(target.get("to", ""))
            canonical = dict(target)
        else:
            target_name = str(target)
            canonical = {"to": target_name}
        if target_name != "root" and not cluster_target:
            resolved = resolve_local_graph_target(
                self._engine._topology,
                self._engine._creatures,
                caller_id=creature_id,
                target=target_name,
            )
            canonical["to"] = resolved.target_id
        edge_id = await self._engine.wire_output(creature_id, canonical)
        return {"edge_id": str(edge_id)}

    async def unwire_output(self, creature_id: str, edge_id: str) -> bool:
        return bool(await self._engine.unwire_output(creature_id, edge_id))

    async def unwire_output_sink(self, creature_id: str, sink_id: str) -> bool:
        return bool(await self._engine.unwire_output_sink(creature_id, sink_id))

    async def attach_policies(self, creature_id: str) -> list[str]:
        return _attach_policies_for(self._engine, creature_id)

    async def session_attach_policies(self, session_id: str) -> list[str]:
        return _session_attach_policies_for(self._engine, session_id)

    async def runtime_graph_snapshot(self) -> dict[str, Any]:
        # ``meta_lookup`` (graph_id -> dict of name/kind/created_at/...)
        # is installed by the API layer at boot via
        # :meth:`set_runtime_graph_meta_lookup` so the terrarium tier
        # doesn't import studio.  Absent on remote services and tests
        # — the snapshot still works with default fields.
        meta_fn = getattr(self, "_meta_lookup", None)
        with one_look():
            async with status_read(self._engine.list_creatures()):
                snap = _build_runtime_graph_snapshot_for(
                    self._engine, meta_lookup=meta_fn
                )
        for graph in snap.get("graphs", []):
            graph.setdefault("node_id", self._node_id)
        return snap

    def set_runtime_graph_meta_lookup(self, fn) -> None:
        """Install a ``(graph_id) -> meta_dict`` callable used by
        :meth:`runtime_graph_snapshot` to enrich each graph with the
        studio-tier session metadata (name/kind/created_at).  Wired
        from ``api/app.py`` boot so the snapshot stays tier-clean.
        Idempotent — overwrites whatever was installed previously.
        """
        self._meta_lookup = fn

    # === Events ===

    def subscribe(
        self,
        filter: EventFilter | None = None,
    ) -> AsyncIterator[EngineEvent]:
        return self._engine.subscribe(filter)


__all__ = [
    "CreatureInfo",
    "LocalTerrariumService",
    "TerrariumService",
    "creature_to_info",
]
