"""Channel layer for the Terrarium engine.

Bridges the pure-data topology (``terrarium.topology``) and the live
``Environment.shared_channels`` registry from ``core.channel``.  Owns
channel injection — when a creature joins a graph that has channels it
listens to, a :class:`ChannelTrigger` is added to its
``trigger_manager``.

Supports both static wiring (declared at recipe-load time) and live
hot-plug (creatures connecting after they're already running).

The engine delegates channel connection behavior to these helpers so topology
mutation and live channel injection remain coordinated.
"""

import asyncio
import time
import weakref
from concurrent.futures import Future
from datetime import datetime
from typing import TYPE_CHECKING, Any

import kohakuterrarium.terrarium.session.coord as _session_coord
import kohakuterrarium.terrarium.graph.topology as _topo
from kohakuterrarium.core.channel import ChannelRegistry
from kohakuterrarium.core.environment import Environment
from kohakuterrarium.errors import SessionNotResumableError
from kohakuterrarium.modules.trigger.channel import ChannelTrigger
from kohakuterrarium.modules.trigger.channel_text import MESSAGE_PROMPT
from kohakuterrarium.terrarium.attention.stamp import stamp
from kohakuterrarium.terrarium.attention.watch import follow_rule
from kohakuterrarium.terrarium.creature.host_resources import TERRARIUM_ENGINE_KEY
from kohakuterrarium.terrarium.creature.naming import record_key
from kohakuterrarium.terrarium.events import (
    ConnectionResult,
    EngineEvent,
    EventKind,
)
from kohakuterrarium.terrarium.graph.identity_engine import (
    resolve_and_guard_connect,
)
from kohakuterrarium.terrarium.graph.team import connect_team
from kohakuterrarium.terrarium.graph.topology import ChannelInfo
from kohakuterrarium.terrarium.service.dto import SentToChannel
from kohakuterrarium.terrarium.session.merge_keys import KeyChanges
from kohakuterrarium.terrarium.session.precopy import topology_change
from kohakuterrarium.terrarium.session.reading import readable_store
from kohakuterrarium.utils.logging import get_logger

if TYPE_CHECKING:
    from kohakuterrarium.terrarium.engine.engine import (
        CreatureRef,
        Terrarium,
    )

logger = get_logger(__name__)

HOW_TO_READ = "read them with `group_channel`, action `read`"


# Environment registration key for the Drive runtime handle. Registered
# only on a Drive-enabled engine's graph environments; the self-service
# Drive tools read it via ``ToolContext.environment.get(DRIVE_SERVICE_KEY)``
# to reach the DriveManager (a disabled engine never registers it, so the
# tools fail closed there).
DRIVE_SERVICE_KEY = "drive_service"


def register_drive_service(env: "Environment", service: Any) -> None:
    """Register the Drive runtime handle on a graph environment (enabled only)."""
    env.register(DRIVE_SERVICE_KEY, service)


async def send_and_confirm(channel: Any, message: Any) -> SentToChannel:
    """Send a message, and wait until each machine with listeners has it or is away."""
    await channel.send(message)
    forwarding = getattr(message, "_forwarding", None)
    outcomes = {} if forwarding is None else await asyncio.shield(forwarding)
    fared = {node: outcome.value for node, outcome in outcomes.items()}
    return SentToChannel(
        message.message_id,
        held_for=tuple(node for node, how in fared.items() if how == "held"),
        not_delivered_to=tuple(node for node, how in fared.items() if how == "lost"),
    )


def register_channel_in_environment(
    registry: ChannelRegistry,
    info: ChannelInfo,
    *,
    maxsize: int = 0,
    engine: "Terrarium | None" = None,
    graph_id: str | None = None,
) -> Any:
    """Ensure the channel exists in the live ``ChannelRegistry``.

    Graph topology channels are always broadcast. When ``engine`` +
    ``graph_id`` are supplied, also installs the persistence callback
    that writes sends to the graph's session store.
    """
    channel = registry.get_or_create(
        info.name,
        channel_type="broadcast",
        maxsize=maxsize,
        description=info.description,
    )
    if engine is not None and graph_id is not None:
        _ensure_channel_persistence(channel, engine, graph_id)
    return channel


def _ensure_channel_persistence(
    channel: Any, engine: "Terrarium", graph_id: str
) -> None:
    """Idempotent on_send → ``store.save_channel_message`` install.

    ``graph_id`` refreshed on every call so merges that move the
    channel home land in the surviving store. Store resolved at call
    time, not at install time.
    """
    channel._terrarium_graph_id = graph_id
    if getattr(channel, "_terrarium_persistence_installed", False):
        return
    engine_ref = weakref.ref(engine)

    def _persist(channel_name: str, message: Any) -> Future | None:
        gid = getattr(channel, "_terrarium_graph_id", None)
        if not gid:
            return None
        live = engine_ref()
        if live is None:
            return None
        ts_attr = getattr(message, "timestamp", None)
        if hasattr(ts_attr, "timestamp"):
            ts = ts_attr.timestamp()
        else:
            ts = time.time()
        content = message.content
        if not isinstance(content, (str, list, dict)):
            content = str(content)
        timestamp_str = (
            ts_attr.isoformat() if hasattr(ts_attr, "isoformat") else str(ts)
        )
        # Persistence payload — same shape for engine event, store
        # write, and cross-node forward.
        shared = {
            **message.fields(),
            "content": content,
            "metadata": dict(message.metadata or {}),
            "ts": ts,
        }
        wire_payload = {**shared, "timestamp": timestamp_str}
        # Emit ``CHANNEL_MESSAGE`` for engine subscribers.
        live._emit(
            EngineEvent(
                kind=EventKind.CHANNEL_MESSAGE,
                graph_id=gid,
                channel=channel_name,
                payload=wire_payload,
            )
        )
        # Cross-node forwarding (``terrarium.broadcast``): if peers are
        # subscribed for this (graph, channel), or another graph here is a
        # part of the same team, forward the send.  Skip
        # for messages flagged ``_injected`` — those came FROM a peer
        # via the broadcast adapter; re-forwarding would loop.
        if not getattr(message, "_injected", False):
            broadcast = getattr(live, "_broadcast_adapter", None)
            if broadcast is not None and (
                broadcast.peers_for(gid, channel_name)
                or broadcast.beside(gid, channel_name)
            ):
                try:
                    loop = asyncio.get_running_loop()
                    message._forwarding = loop.create_task(
                        broadcast.forward_send(gid, channel_name, wire_payload)
                    )
                except RuntimeError:
                    # No running loop — silently drop.  We can't
                    # forward from a non-loop context (e.g. sync test
                    # paths).
                    pass
        store = getattr(live, "_session_stores", {}).get(gid)
        if store is None:
            return None
        try:
            return store.submit(_save_message, store, channel_name, shared)
        except Exception as exc:
            _not_saved(channel_name, exc)
            return None

    async def _find_recorded(message_id: str) -> dict | None:
        live = engine_ref()
        gid = getattr(channel, "_terrarium_graph_id", None)
        store = live._session_stores.get(gid) if live is not None else None
        if store is None:
            return None
        found = await store.run(store.find_channel_message, channel.name, message_id)
        return found[1] if found else None

    def _stamp(message: Any) -> None:
        live = engine_ref()
        gid = getattr(channel, "_terrarium_graph_id", None)
        if live is not None and gid:
            stamp(live, gid, channel.name, message)

    channel.on_send(_persist)
    channel.before_send = _stamp
    channel.find_recorded = _find_recorded
    channel._terrarium_persistence_installed = True


def _save_message(store: Any, channel_name: str, row: dict) -> None:
    """Record a message in the file (requires blocking); a failure is only logged."""
    try:
        store.save_channel_message(channel_name, row)
    except Exception as exc:
        _not_saved(channel_name, exc)


def _not_saved(channel_name: str, exc: Exception) -> None:
    logger.warning(
        "channel persistence failed",
        channel=channel_name,
        error=str(exc),
        exc_info=True,
    )


def bind_creature_to_environment(creature: Any, env: Environment) -> None:
    """Repoint a creature's agent + executor at ``env``.

    Called from :meth:`Terrarium.add_creature` (when the creature joins
    an existing graph) and from :func:`_merge_environment_into` (when
    two graphs merge). Without this, the creature's
    ``ToolContext.environment.shared_channels`` points at the env it was
    *built* with — which may be empty or different from the surviving
    graph's env.
    """
    if getattr(creature.agent, "environment", None) is not env:
        creature.agent.environment = env
    executor = getattr(creature.agent, "executor", None)
    if executor is not None and getattr(executor, "_environment", None) is not env:
        executor._environment = env


def register_engine_handle(env: Environment, engine: "Terrarium") -> None:
    """Register a weakref to ``engine`` on ``env`` under
    :data:`TERRARIUM_ENGINE_KEY`. Idempotent — overwrites any prior
    registration with a fresh weakref."""
    env.register(TERRARIUM_ENGINE_KEY, weakref.ref(engine))
    connect_team(env, engine)


def inject_channel_trigger(
    agent: Any,
    *,
    subscriber_id: str,
    channel_name: str,
    registry: ChannelRegistry,
    prompt: str | None = None,
    ignore_sender: str | None = None,
    ignore_sender_id: str | None = None,
) -> str:
    """Make ``agent`` listen on a channel, and return the trigger's id.

    The subscription exists when this returns, so a message sent right after
    it is received. A running agent reads it at once, one that is not started
    yet when it starts. Injecting again replaces the trigger; what the old one
    had not read yet goes on the agent's queue first.

    ``ignore_sender_id`` is the creature id whose own messages are skipped; it
    tells creatures of one name apart, which ``ignore_sender`` cannot.
    """
    prompt = prompt or MESSAGE_PROMPT
    if ignore_sender_id is None:
        # ``install_output_wiring_resolver`` stamps ``_creature_id`` on
        # the agent at wiring time; fall back to that so we don't need
        # every caller to thread the id through.
        ignore_sender_id = getattr(agent, "_creature_id", None) or getattr(
            agent, "creature_id", None
        )
    trigger = ChannelTrigger(
        channel_name=channel_name,
        subscriber_id=f"{subscriber_id}_{channel_name}",
        prompt=prompt,
        ignore_sender=ignore_sender or subscriber_id,
        ignore_sender_id=ignore_sender_id,
        registry=registry,
    )
    follow_rule(agent, trigger)
    trigger_id = f"channel_{subscriber_id}_{channel_name}"

    _teardown_existing_trigger(agent, trigger_id)
    agent.trigger_manager._triggers[trigger_id] = trigger
    agent.trigger_manager._created_at[trigger_id] = datetime.now()
    agent.trigger_manager.bind_hosts()
    trigger.subscribe()
    _spawn_trigger_runner(agent, trigger_id, trigger)
    logger.debug(
        "Injected channel trigger",
        subscriber=subscriber_id,
        channel=channel_name,
        trigger_id=trigger_id,
    )
    return trigger_id


def tell_of_earlier(engine: "Terrarium", creature: Any, channel_name: str) -> None:
    """Have the first message a new listener gets say that there are earlier ones."""
    trigger = creature.agent.trigger_manager._triggers.get(
        f"channel_{record_key(creature)}_{channel_name}"
    )
    if trigger is None:
        return
    store = readable_store(engine, creature.graph_id)
    if store is not None:
        count = len(store.get_channel_message_keys(channel_name))
    else:
        registry = engine._environments[creature.graph_id].shared_channels
        count = len(registry.get(channel_name).history)

    def note() -> str:
        # Another machine may have more than is recorded here.
        adapter = getattr(engine, "_broadcast_adapter", None)
        links = adapter.links_of(creature.graph_id) if adapter is not None else {}
        if any(channel_name in shared for shared in links.values()):
            return f"(The channel may have earlier messages; {HOW_TO_READ}.)"
        if not count:
            return ""
        return f"(Earlier messages in the channel: {count}; {HOW_TO_READ}.)"

    trigger.first_note = note


def restore_listen_triggers(creature: Any) -> list[str]:
    """Re-install listen triggers missing from a creature's agent.

    Stopping an agent clears every trigger, so a creature started again keeps
    its listen edges but hears nothing until this runs. Returns the channels
    restored; channels absent from the creature's environment are skipped.
    """
    agent = creature.agent
    registry = getattr(getattr(agent, "environment", None), "shared_channels", None)
    manager = getattr(agent, "trigger_manager", None)
    if registry is None or manager is None:
        return []
    restored = []
    for channel_name in creature.listen_channels:
        if f"channel_{record_key(creature)}_{channel_name}" in manager._triggers:
            continue
        if registry.get(channel_name) is None:
            continue
        inject_channel_trigger(
            agent,
            subscriber_id=record_key(creature),
            channel_name=channel_name,
            registry=registry,
            ignore_sender=creature.name,
            ignore_sender_id=creature.creature_id,
        )
        restored.append(channel_name)
    return restored


def remove_channel_trigger(
    agent: Any,
    *,
    subscriber_id: str,
    channel_name: str,
) -> bool:
    """End the listening set up by :func:`inject_channel_trigger`.

    Messages sent before still reach the creature. Returns whether it listened.
    """
    trigger_id = f"channel_{subscriber_id}_{channel_name}"
    if trigger_id not in agent.trigger_manager._triggers:
        return False
    _teardown_existing_trigger(agent, trigger_id)
    agent.trigger_manager._created_at.pop(trigger_id, None)
    logger.debug(
        "Removed channel trigger",
        subscriber=subscriber_id,
        channel=channel_name,
        trigger_id=trigger_id,
    )
    return True


def _teardown_existing_trigger(agent: Any, trigger_id: str) -> None:
    """Remove a trigger if present and queue what it had not read yet.

    Works without a running event loop, for wiring made before the start.
    """
    manager = getattr(agent, "trigger_manager", None)
    if manager is None:
        return
    triggers = getattr(manager, "_triggers", None)
    if triggers is None:
        return
    existing = triggers.get(trigger_id)
    if existing is None:
        return
    release = getattr(existing, "release", None)
    unread = release() if callable(release) else []
    if unread:
        manager.post_unread(trigger_id, unread)
    triggers.pop(trigger_id, None)
    tasks = getattr(manager, "_tasks", None)
    if isinstance(tasks, dict):
        task = tasks.pop(trigger_id, None)
        if task is not None and not task.done():
            task.cancel()
    stop = getattr(existing, "stop", None)
    if callable(stop):
        try:
            asyncio.get_running_loop()
            asyncio.create_task(stop())
        except RuntimeError:
            pass


def _spawn_trigger_runner(agent: Any, trigger_id: str, trigger: Any) -> None:
    """Start the trigger and attach its run-loop task to the manager.

    Does nothing for an agent that is not running or outside an event loop:
    ``start_all`` starts the trigger with the agent.
    """
    manager = getattr(agent, "trigger_manager", None)
    if manager is None:
        return
    if not hasattr(manager, "_run_loop") or not isinstance(
        getattr(manager, "_tasks", None), dict
    ):
        return
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return

    if not getattr(agent, "_running", True):
        return

    def _registered_id() -> str | None:
        return next(
            (key for key, value in manager._triggers.items() if value is trigger), None
        )

    async def _run() -> None:
        if _registered_id() is None:
            return
        start = getattr(trigger, "start", None)
        if callable(start):
            await start()
        current_id = _registered_id()
        if current_id is None:
            return
        if current_id in manager._tasks and not manager._tasks[current_id].done():
            return
        manager._tasks[current_id] = asyncio.create_task(
            manager._run_loop(current_id, trigger),
            name=f"trigger_{current_id}",
        )

    asyncio.create_task(_run())


# ---------------------------------------------------------------------------
# engine-level connect / disconnect — bodies of Terrarium.connect /
# Terrarium.disconnect.  Kept here to share the channel-injection
# bookkeeping with :func:`inject_channel_trigger` etc.
# ---------------------------------------------------------------------------


async def connect_creatures(
    engine: "Terrarium",
    sender: "CreatureRef",
    receiver: "CreatureRef",
    *,
    channel: str | None = None,
    into: "CreatureRef | None" = None,
) -> ConnectionResult:
    """Body of :meth:`Terrarium.connect` — see the engine docstring.

    Cross-graph connects merge the two graphs and union their
    environments so all creatures in the new combined graph see the
    same channel registry.
    """
    sid = engine._resolve_creature_id(sender)
    rid = engine._resolve_creature_id(receiver)
    graph_ids = _guard_merge(engine, sid, rid)
    async with topology_change(
        engine,
        graph_ids,
        lambda state: _topo.connect(
            state, sid, rid, channel=channel or _name_between(engine, sid, rid)
        )[1],
    ):
        _guard_merge(engine, sid, rid)
        name = channel or _name_between(engine, sid, rid)
        joined = engine.get_creature(into).graph_id if into else ""
        return _connect(engine, sid, rid, name, joined)


def _name_between(engine: "Terrarium", sid: str, rid: str) -> str:
    """The name of a channel made without one: who talks to whom, and free there."""
    sender, receiver = engine.get_creature(sid), engine.get_creature(rid)
    base = name = channel_between(sender.name, receiver.name)
    graphs = [engine._topology.graph_of(cid) for cid in (sid, rid)]
    number = 1
    while any(name in graph.channels for graph in graphs):
        number += 1
        name = f"{base}_{number}"
    return name


def channel_between(sender: str, receiver: str) -> str:
    """What a channel from one creature to another is called."""
    return f"{sender}_to_{receiver}"


def _guard_merge(engine: "Terrarium", a_id: str, b_id: str) -> list[str]:
    """Refuse to merge graphs that share a creature name; return both graph ids."""
    graph_ids = [
        engine._topology.creature_to_graph[engine.get_creature(cid).creature_id]
        for cid in (a_id, b_id)
    ]
    if graph_ids[0] == graph_ids[1]:
        return graph_ids
    if any(graph_id in engine._session_stores for graph_id in graph_ids):
        names = [
            engine._creatures[cid].name
            for graph_id in graph_ids
            for cid in engine._topology.graphs[graph_id].creature_ids
            if cid in engine._creatures
        ]
        duplicates = sorted({name for name in names if names.count(name) > 1})
        if duplicates:
            raise SessionNotResumableError(
                "Cannot merge persisted graphs with duplicate creature names: "
                + ", ".join(duplicates)
            )
    resolve_and_guard_connect(engine, a_id, b_id)
    return graph_ids


def _connect(
    engine: "Terrarium", sid: str, rid: str, channel: str, into: str
) -> ConnectionResult:
    """Apply a connect to the engine in one loop step."""
    sender_creature = engine.get_creature(sid)
    receiver_creature = engine.get_creature(rid)
    channel_name, delta = _topo.connect(engine._topology, sid, rid, channel=channel)
    if delta.kind == "merge":
        # The kept graph's id is delta.new_graph_ids[0].  Move every
        # channel + re-point every trigger from the dropped env into
        # the kept env, then drop the env entry for the orphan graph.
        keep_gid = delta.new_graph_ids[0]
        drop_gids = [g for g in delta.old_graph_ids if g != keep_gid]
        renames = _separate_merged_keys(engine, delta)
        for drop_gid in drop_gids:
            _merge_environment_into(engine, keep_gid, drop_gid)
        # Update graph_id on every moved creature.
        for cid in delta.affected_creatures:
            c = engine._creatures.get(cid)
            if c is not None:
                c.graph_id = engine._topology.creature_to_graph.get(cid, c.graph_id)
        # Coordinate session-store side of the merge.
        _session_coord.apply_merge(engine, delta, renames, into=into)
        _tell_merge_listeners(engine, keep_gid)
        _emit_session_kind_changed(engine, keep_gid, drop_gids, delta)

    gid = sender_creature.graph_id  # refreshed by the loop above
    env = engine._environments[gid]
    info = engine._topology.graphs[gid].channels[channel_name]
    register_channel_in_environment(
        env.shared_channels, info, engine=engine, graph_id=gid
    )
    # A merge has already made every listener of the kept graph listen.
    if delta.kind == "merge":
        trigger_id = f"channel_{record_key(receiver_creature)}_{channel_name}"
    else:
        trigger_id = inject_channel_trigger(
            receiver_creature.agent,
            subscriber_id=record_key(receiver_creature),
            channel_name=channel_name,
            registry=env.shared_channels,
            ignore_sender=receiver_creature.name,
            ignore_sender_id=receiver_creature.creature_id,
        )
    if channel_name not in receiver_creature.listen_channels:
        receiver_creature.listen_channels.append(channel_name)
        tell_of_earlier(engine, receiver_creature, channel_name)
    if channel_name not in sender_creature.send_channels:
        sender_creature.send_channels.append(channel_name)

    # Always emit so engine subscribers (notably the runtime-graph
    # prompt block) refresh both creatures' system prompts. ``delta.kind``
    # is "merge" for cross-graph connects, "nothing" for intra-graph —
    # both still mutate listen/send lists, so prompts must update.
    engine._emit(
        EngineEvent(
            kind=EventKind.TOPOLOGY_CHANGED,
            graph_id=gid,
            payload={
                "kind": delta.kind,
                "old_graph_ids": list(delta.old_graph_ids),
                "new_graph_ids": list(delta.new_graph_ids),
                "affected": sorted(delta.affected_creatures)
                or sorted({sender_creature.creature_id, receiver_creature.creature_id}),
            },
        )
    )
    return ConnectionResult(
        channel=channel_name,
        trigger_id=trigger_id,
        delta_kind=delta.kind,
        graph_id=gid,
    )


async def ensure_same_graph(
    engine: "Terrarium", a: "CreatureRef", b: "CreatureRef", *, into: str = ""
) -> str:
    """Merge ``a``'s and ``b``'s graphs without creating a channel.

    Used by callers (e.g. cross-graph output wiring) that need both
    creatures in the same graph to function but don't want the
    channel/trigger side effects ``connect_creatures`` brings.  Returns
    the surviving graph id (unchanged if both creatures were already
    in the same graph).  ``into`` is the graph that the other one joins, empty
    where nobody says it.
    """
    sid = engine._resolve_creature_id(a)
    rid = engine._resolve_creature_id(b)
    graph_ids = _guard_merge(engine, sid, rid)
    async with topology_change(
        engine, graph_ids, lambda state: _topo._ensure_same_graph(state, sid, rid)
    ):
        _guard_merge(engine, sid, rid)
        delta = _topo._ensure_same_graph(engine._topology, sid, rid)
        if delta.kind != "merge":
            return engine._topology.creature_to_graph[sid]
        keep_gid = delta.new_graph_ids[0]
        drop_gids = [g for g in delta.old_graph_ids if g != keep_gid]
        renames = _separate_merged_keys(engine, delta)
        for drop_gid in drop_gids:
            _merge_environment_into(engine, keep_gid, drop_gid)
        for cid in delta.affected_creatures:
            creature = engine._creatures.get(cid)
            if creature is not None:
                creature.graph_id = engine._topology.creature_to_graph.get(
                    cid, creature.graph_id
                )
        _session_coord.apply_merge(engine, delta, renames, into=into)
    checkpoint = getattr(engine, "checkpoint_graph", None)
    if checkpoint is not None:
        await checkpoint(keep_gid)
    _tell_merge_listeners(engine, keep_gid)
    _emit_session_kind_changed(engine, keep_gid, drop_gids, delta)
    # Drain the Drive row movement this merge stashed before returning.
    # ``apply_merge`` only stashes the capture; without draining here a caller
    # like ``group_wire`` that invokes this primitive directly (not through
    # ``Terrarium.connect``) would leave the absorbed graph's Drive rows in its
    # obsolete manager until some unrelated later topology op. Idempotent — a
    # subsequent engine-level drain finds nothing pending.
    await engine._drain_drive_topology()
    checkpoint = getattr(engine, "checkpoint_graph", None)
    if checkpoint is not None:
        await checkpoint(keep_gid)
    engine._emit(
        EngineEvent(
            kind=EventKind.TOPOLOGY_CHANGED,
            graph_id=keep_gid,
            payload={
                "kind": delta.kind,
                "old_graph_ids": list(delta.old_graph_ids),
                "new_graph_ids": list(delta.new_graph_ids),
                "affected": sorted(delta.affected_creatures),
            },
        )
    )
    return keep_gid


# Called after every merge of two graphs; ``studio.sessions.registry`` listens.
_merge_listeners: list = []


def register_merge_listener(callback) -> None:
    """Register a ``callback(engine, session_id)`` to fire after each
    successful graph merge.  Idempotent on identity."""
    if callback not in _merge_listeners:
        _merge_listeners.append(callback)


def _emit_session_kind_changed(
    engine: "Terrarium",
    keep_gid: str,
    drop_gids: list[str],
    delta: Any,
) -> None:
    """Emit a ``SESSION_KIND_CHANGED`` event after a graph merge.

    The frontend rail keys agent-vs-terrarium WS attach off session
    ``kind`` — without an explicit signal, a panel attached to a
    pre-merge solo creature keeps using the creature WS endpoint while
    the same id is now a terrarium session, and the user sees the
    mismatch as "messages disappear".  Emitting lets the frontend
    re-attach against the correct shape.
    """
    g = engine._topology.graphs.get(keep_gid)
    creature_count = len(g.creature_ids) if g is not None else 0
    new_kind = "terrarium" if creature_count > 1 else "creature"
    engine._emit(
        EngineEvent(
            kind=EventKind.SESSION_KIND_CHANGED,
            graph_id=keep_gid,
            payload={
                "session_id": keep_gid,
                "kind": new_kind,
                "absorbed_session_ids": list(drop_gids),
                "creature_count": creature_count,
                "delta_kind": getattr(delta, "kind", "merge"),
            },
        )
    )


def _tell_merge_listeners(engine: "Terrarium", session_id: str) -> None:
    """Notify every registered listener that ``session_id`` has just
    absorbed another graph.  Listener exceptions are swallowed so a
    single misbehaving subscriber can't break the merge path."""
    for callback in list(_merge_listeners):
        try:
            callback(engine, session_id)
        except Exception:
            logger.warning(
                "merge listener raised",
                listener=getattr(callback, "__name__", "?"),
                exc_info=True,
            )


def _separate_merged_keys(engine: "Terrarium", delta: Any) -> KeyChanges:
    """Re-key merged creatures that share a record key, dropping their old triggers.

    :func:`_merge_environment_into` installs the triggers under the new keys.
    """
    renames = _session_coord.separate_merged_keys(engine, delta)
    for gid, changed in renames.items():
        ids = delta.old_creature_ids_by_graph.get(gid, ())
        members = [engine._creatures[cid] for cid in ids if cid in engine._creatures]
        by_key = {record_key(creature): creature for creature in members}
        for key, new_key in changed.items():
            creature = by_key.get(new_key)
            for channel_name in creature.listen_channels if creature else ():
                remove_channel_trigger(
                    creature.agent, subscriber_id=key, channel_name=channel_name
                )
    return renames


def _merge_environment_into(engine: "Terrarium", keep_gid: str, drop_gid: str) -> None:
    """Union the dropped graph's environment into the surviving one.

    The topology merge has already happened by the time this is called,
    so ``keep_g.channels`` carries both graphs' channels. We iterate
    every post-merge channel and ensure it's registered in the kept
    env's :class:`ChannelRegistry` (idempotent for channels that were
    already there). Then we repoint every creature now in the kept
    graph at the kept env and re-inject their listen-channel triggers
    using the kept registry, so messages flowing into the kept env are
    actually delivered.
    """
    keep_env = engine._environments[keep_gid]
    drop_env = engine._environments.pop(drop_gid, None)
    if drop_env is None:
        return
    keep_g = engine._topology.graphs[keep_gid]

    # Copy channels.  Both registries store ``BaseChannel`` objects;
    # we re-create rather than alias so ownership is unambiguous.
    # Pass ``engine`` + ``graph_id`` so the persistence callback's
    # captured ``_terrarium_graph_id`` refreshes to the surviving gid.
    for ch_name, info in keep_g.channels.items():
        register_channel_in_environment(
            keep_env.shared_channels, info, engine=engine, graph_id=keep_gid
        )

    # Make sure the kept env carries a live engine handle so group tools
    # invoked on creatures that just got pulled into this graph can
    # resolve the engine.
    register_engine_handle(keep_env, engine)
    keep_env.team_notes.join(drop_env.team_notes.rows())

    # Re-inject triggers for creatures whose graph_id is now keep_gid
    # but whose existing triggers still point at drop_env.
    for cid in keep_g.creature_ids:
        creature = engine._creatures.get(cid)
        if creature is None:
            continue
        # Repoint the agent's environment + executor at the surviving
        # one. Without this, tools that read ``context.environment``
        # (notably send_message resolving shared channels) keep seeing
        # the *dropped* registry — which is empty for a freshly-merged
        # solo creature, so every channel send fails with "Available
        # channels — none" even though the surviving graph has them.
        bind_creature_to_environment(creature, keep_env)
        for ch_name in keep_g.listen_edges.get(cid, set()):
            # remove any stale trigger (pointing at drop_env) and
            # inject a fresh one pointing at keep_env.
            remove_channel_trigger(
                creature.agent,
                subscriber_id=record_key(creature),
                channel_name=ch_name,
            )
            inject_channel_trigger(
                creature.agent,
                subscriber_id=record_key(creature),
                channel_name=ch_name,
                registry=keep_env.shared_channels,
                ignore_sender=creature.name,
                ignore_sender_id=creature.creature_id,
            )


# ``disconnect_creatures``, ``apply_split_bookkeeping``, and
# ``remove_channel_from_graph`` all live in
# :mod:`terrarium.channel_lifecycle`. Keeping them in the sibling
# module satisfies two constraints at once: the 600-line per-file
# budget on this file, and the layer-graph rule that
# ``channels`` <-> ``channel_lifecycle`` must not cycle.
