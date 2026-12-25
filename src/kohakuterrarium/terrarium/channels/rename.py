"""In-place channel names for local live graphs."""

import time
from typing import Any

from kohakuterrarium.errors import ChannelRenameError
from kohakuterrarium.terrarium.creature.naming import record_key
from kohakuterrarium.terrarium.events import EngineEvent, EventKind
from kohakuterrarium.terrarium.graph.topology import rename_channel


def rename_live_channel(
    engine: Any,
    graph_id: str,
    old: str,
    new: str,
    *,
    persist: bool = True,
    across: bool = False,
) -> str:
    """Rename topology, delivery state, and history metadata synchronously.

    With ``across`` the caller renames the channel on every machine that has it.
    """
    new = new.strip()
    if not new or len(new) > 64 or ":" in new:
        raise ValueError("Channel name must contain 1–64 characters and no ':'")
    graph = engine._topology.graphs[graph_id]
    info = graph.channels[old]
    if info.direct:
        raise ChannelRenameError(
            "direct_channel_unsupported", "Direct channels cannot be renamed"
        )
    broadcast = getattr(engine, "_broadcast_adapter", None)
    peer_maps = [
        mapping
        for attr in ("_subs", "_my_subs")
        if isinstance(mapping := getattr(broadcast, attr, None), dict)
    ]
    if not across and any(
        peers
        for mapping in peer_maps
        for (gid, _), peers in mapping.items()
        if gid == graph_id
    ):
        raise ChannelRenameError(
            "mixed_node_unsupported", "The session spans multiple nodes"
        )
    if old == new:
        return new
    creatures = [engine._creatures[cid] for cid in graph.creature_ids]
    if new in graph.channels or any(c.name == new for c in creatures):
        raise ChannelRenameError("name_taken", f"Name {new!r} is already in use")
    registry = engine._environments[graph_id].shared_channels
    channel = registry._channels[old]
    if new in registry._channels:
        raise ChannelRenameError("name_taken", f"Name {new!r} is already in use")
    records_by_name = getattr(registry, "_channel_renames", {})
    registry._channel_renames = records_by_name
    mappings = [graph.channels, registry._channels, records_by_name, *peer_maps]
    attributes = [(channel, "name", channel.name, new)]
    lists = []
    sets = [
        (names, set(names))
        for edges in (graph.listen_edges, graph.send_edges)
        for names in edges.values()
    ]
    rekeys = []
    managers = []
    subscribers = getattr(channel, "_subscribers", {})
    mappings.append(subscribers)
    for creature in creatures:
        for names in (creature.listen_channels, creature.send_channels):
            lists.append((names, list(names)))
        manager = creature.agent.trigger_manager
        managers.append(manager)
        for trigger_id, trigger in list(manager._triggers.items()):
            if getattr(trigger, "channel_name", None) != old:
                continue
            new_id = (
                f"channel_{record_key(creature)}_{new}"
                if trigger_id == f"channel_{record_key(creature)}_{old}"
                else trigger_id
            )
            for attr in ("_triggers", "_created_at", "_tasks"):
                mapping = getattr(manager, attr, {})
                if new_id != trigger_id and new_id in mapping:
                    raise ChannelRenameError(
                        "name_taken", f"Trigger {new_id!r} already exists"
                    )
                mappings.append(mapping)
                rekeys.append((mapping, trigger_id, new_id))
            attributes.append((trigger, "channel_name", old, new))
            sub_id = trigger.subscriber_id
            new_sub_id = (
                f"{record_key(creature)}_{new}"
                if sub_id == f"{record_key(creature)}_{old}"
                else sub_id
            )
            if new_sub_id != sub_id and new_sub_id in subscribers:
                raise ChannelRenameError(
                    "name_taken", f"Subscriber {new_sub_id!r} already exists"
                )
            attributes.append((trigger, "subscriber_id", sub_id, new_sub_id))
            rekeys.append((subscribers, sub_id, new_sub_id))
            subscription = getattr(trigger, "_subscription", None)
            if subscription is not None and sub_id is not None:
                attributes.append(
                    (
                        subscription,
                        "subscriber_id",
                        subscription.subscriber_id,
                        new_sub_id,
                    )
                )
    backups = [(mapping, dict(mapping)) for mapping in mappings]
    stores = []
    if persist:
        store = engine._session_stores.get(graph_id)
        if store is not None:
            records = store.load_meta().get("channel_renames", [])
            stores.append((store, records))
    try:
        rename_channel(engine._topology, graph_id, old, new)
        registry._channels[new] = registry._channels.pop(old)
        for previous, target in list(records_by_name.items()):
            if target == old:
                records_by_name[previous] = new
        records_by_name[old] = new
        records_by_name.pop(new, None)
        channel.name = new
        for names, _ in lists:
            names[:] = [new if name == old else name for name in names]
        for mapping, previous, renamed in rekeys:
            if previous in mapping:
                mapping[renamed] = mapping.pop(previous)
        for obj, attr, _, value in attributes[1:]:
            setattr(obj, attr, value)
        for mapping in peer_maps:
            if (graph_id, old) in mapping:
                mapping[graph_id, new] = mapping.pop((graph_id, old))
        if broadcast is not None:
            broadcast.channel_renamed(graph_id, old, new)
        for store, records in stores:
            store.meta["channel_renames"] = [
                *records,
                {
                    "old": old,
                    "new": new,
                    "upto": store._channel_seq.get(old, 0),
                    "ts": time.time(),
                },
            ]
        if persist:
            for manager in managers:
                persist_triggers = getattr(manager, "_persist_resumable_triggers", None)
                if persist_triggers is not None:
                    persist_triggers()
        engine._emit(
            EngineEvent(
                kind=EventKind.TOPOLOGY_CHANGED,
                graph_id=graph_id,
                payload={
                    "kind": "channel_renamed",
                    "old": old,
                    "new": new,
                    "affected": sorted(graph.creature_ids),
                },
            )
        )
    except BaseException:
        for mapping, backup in backups:
            mapping.clear()
            mapping.update(backup)
        for names, backup in sets:
            names.clear()
            names.update(backup)
        for names, backup in lists:
            names[:] = backup
        for obj, attr, value, _ in attributes:
            setattr(obj, attr, value)
        if broadcast is not None:
            broadcast.channel_renamed(graph_id, new, old)
        for store, records in stores:
            store.meta["channel_renames"] = records
        if persist:
            for manager in managers:
                persist_triggers = getattr(manager, "_persist_resumable_triggers", None)
                if persist_triggers is not None:
                    persist_triggers()
        raise
    return new
