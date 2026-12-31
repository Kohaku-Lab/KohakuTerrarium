"""What a creature is called and what its records are kept under.

``Creature.name`` is shown and may change at any time. The record key is fixed
when the creature joins the engine and keys everything saved or registered for
it: events, snapshots, state, plugin state, sub-agent runs, channel triggers.
"""

from collections.abc import Iterable
from typing import TYPE_CHECKING, Any

from kohakuterrarium.external.types import is_guest
from kohakuterrarium.session.creature_ids import is_minted_key, next_free
from kohakuterrarium.session.store.events.discovery import is_agent

if TYPE_CHECKING:
    from kohakuterrarium.terrarium.engine.engine import Terrarium


def record_key(creature: Any) -> str:
    """The fixed name ``creature``'s records and triggers are kept under."""
    config = getattr(getattr(creature, "agent", None), "config", None)
    key = getattr(config, "name", None)
    return key if isinstance(key, str) and key else creature.name


def set_record_key(creature: Any, key: str) -> None:
    """Record everything the creature saves from now on under ``key``.

    Its agent goes on knowing the name it was created with, for what outlives the session.
    """
    agent = getattr(creature, "agent", None)
    if getattr(creature, "config", None) is not None:
        creature.config.name = key
    if agent is None:
        return
    agent.created_name = first_name(creature)
    if getattr(agent, "config", None) is not None:
        agent.config.name = key
    trigger_manager = getattr(agent, "trigger_manager", None)
    if trigger_manager is not None and hasattr(trigger_manager, "_agent_name"):
        trigger_manager._agent_name = key
        if callable(getattr(trigger_manager, "bind_hosts", None)):
            trigger_manager.bind_hosts()
    compact_manager = getattr(agent, "compact_manager", None)
    if compact_manager is not None and hasattr(compact_manager, "_agent_name"):
        compact_manager._agent_name = key
    subagent_manager = getattr(agent, "subagent_manager", None)
    if subagent_manager is not None and hasattr(subagent_manager, "_parent_name"):
        subagent_manager._parent_name = key
    plugins = getattr(agent, "plugins", None)
    if callable(getattr(plugins, "set_agent_name", None)):
        plugins.set_agent_name(agent.created_name)
    # Attached-agent recorders use ``<host>:attached:...`` prefixes, which stay.
    session_output = getattr(agent, "_session_output", None)
    if session_output is not None:
        old = getattr(session_output, "_agent_name", None)
        session_output._agent_name = key
        if getattr(session_output, "_event_key_prefix", None) == old:
            session_output._event_key_prefix = key


def is_renamed(creature: Any) -> bool:
    """Whether the creature is shown under another name than its records."""
    return creature.name != record_key(creature)


def first_name(creature: Any) -> str:
    """The name ``creature`` was created with."""
    return getattr(creature, "created_name", "") or creature.name


def saved_first_name(item: Any) -> str:
    """The first name of a creature saved in a manifest.

    A record key made from the creature's id was never its name, so what it is
    shown as counts then.
    """
    if item.created_name:
        return item.created_name
    minted = is_minted_key(item.name, item.creature_id, item.former_ids)
    return item.display_name if minted and item.display_name else item.name


def graph_members(engine: "Terrarium", graph_id: str) -> list[Any]:
    """The creatures of a graph in the order they joined."""
    graph = engine._topology.graphs.get(graph_id)
    ids = graph.creature_ids if graph is not None else ()
    members = [engine._creatures.get(cid) for cid in ids]
    return [one for one in members if one is not None]


def as_member(creature: Any) -> tuple[str, str, bool]:
    """What :func:`root_id` asks of a creature."""
    return creature.creature_id, creature.name, bool(creature.is_privileged)


def root_id(members: Iterable[tuple[str, str, bool]]) -> str:
    """Whom ``root`` means among ``members`` (id, name, privileged) of a graph, given in the
    order they joined: the privileged one with that id, else with that name, else the first.
    Empty when nobody leads. Agents from outside KT are for the caller to leave out."""
    leaders = [(cid, name) for cid, name, privileged in members if privileged]
    return min(
        leaders, key=lambda one: (one[0] != "root", one[1] != "root"), default=("",)
    )[0]


def find_called(members: list[Any], name: str) -> Any | None:
    """The one creature ``name`` means: by current name, else by an earlier one."""
    owners = [c for c in members if c.name == name] or [
        c for c in members if name in {record_key(c), *getattr(c, "former_names", ())}
    ]
    return owners[0] if len(owners) == 1 else None


def pin_wiring(members: list[Any], name: str) -> None:
    """Point output wiring that says ``name`` at the id of who it means today.

    Called before ``name`` is taken by another creature of the same graph.
    """
    owner = find_called(members, name)
    if owner is None:
        return
    for creature in members:
        config = getattr(creature.agent, "config", None)
        for entry in getattr(config, "output_wiring", None) or []:
            if getattr(entry, "to", None) == name:
                entry.to = owner.creature_id


def show_name(creature: Any, name: str) -> None:
    """Change only what ``creature`` is called."""
    old = creature.name
    if name != old and not getattr(creature, "created_name", ""):
        creature.created_name = old
    known = [*getattr(creature, "former_names", ()), old]
    creature.former_names = [n for n in dict.fromkeys(known) if n != name]
    creature.name = name
    executor = getattr(creature.agent, "executor", None)
    if executor is not None and hasattr(executor, "_agent_name"):
        executor._agent_name = name


def rename_creature(engine: "Terrarium", creature: Any, name: str) -> None:
    """Show a live creature under ``name``; its records and wiring stay its own."""
    old = creature.name
    if old == name:
        return
    members = graph_members(engine, creature.graph_id)
    pin_wiring(members, name)
    if old != record_key(creature):
        # Only the record key survives a restart as a second name.
        pin_wiring(members, old)
    show_name(creature, name)
    for member in members:
        manager = getattr(member.agent, "trigger_manager", None)
        for trigger in list(getattr(manager, "_triggers", {}).values()):
            if getattr(trigger, "filter_sender", None) == old:
                trigger.filter_sender = name


def claim_record_key(engine: "Terrarium", creature: Any, graph_id: str) -> None:
    """Give a joining creature its own key when its name is or was another's record key."""
    members = graph_members(engine, graph_id)
    pin_wiring(members, creature.name)
    together = engine._merging_graphs
    graphs = together if graph_id in together else (graph_id,)
    guest = is_guest(creature)
    used = {key for gid in graphs for key in _used_keys(engine, gid, guest=guest)}
    if record_key(creature) in used:
        set_record_key(creature, next_free(creature.creature_id, used))


def joined_keys(engine: "Terrarium", graph_id: str) -> set[str]:
    """Names in the graph's store that another name's history is read from."""
    store = engine._session_stores.get(graph_id)
    return set(store.joined.hidden_names()) if store is not None else set()


def _used_keys(engine: "Terrarium", graph_id: str, *, guest: bool = False) -> set[str]:
    """Record keys a creature joining the graph cannot have.

    Those of removed creatures too: what the session keeps of them stays theirs. A guest
    goes on with its own.
    """
    members = graph_members(engine, graph_id)
    used = {record_key(member) for member in members} | joined_keys(engine, graph_id)
    store = engine._session_stores.get(graph_id)
    if store is None or guest or getattr(store, "_closed", False):
        return used
    recorded = {name for name in store.event_ends() if is_agent(name)}
    return used | set(store.meta.get("agents") or ()) | recorded
