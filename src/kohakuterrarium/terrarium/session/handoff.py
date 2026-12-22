"""Move a live agent from one session store to the copy of its session."""

from typing import Any

from kohakuterrarium.core.agent.history.compact import stage_live_compact_state
from kohakuterrarium.session.attach.service import rebind_attached_agents
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.terrarium.session.event_ids import EventIdMap, remap_references


def hand_off_agent(
    agent: Any,
    store: SessionStore | None,
    event_ids: dict[str, EventIdMap],
    *,
    previous_key: str | None = None,
) -> None:
    """Attach ``agent`` to ``store``, where its recorded events have new ids.

    What the running turn refers to by event id, and every round, sub-agent run
    and attached agent it has open, continue in ``store``. The previous sink
    must have been flushed. Without a ``store`` the agent stops recording.
    ``previous_key`` is the agent's record key in the store it leaves, whose
    namespaces ``event_ids`` is keyed by; by default the current one.
    """
    previous = getattr(agent, "session_store", None)
    name = getattr(getattr(agent, "config", None), "name", "")
    if store is None:
        _rebind_running_subagents(agent, None)
    elif previous is not None and previous is not store:
        old_name = previous_key or name
        ids = event_ids.get(old_name) or EventIdMap()
        _remap_live_references(agent, ids)
        output = getattr(agent, "_session_output", None)
        if output is not None:
            output.rebind(store, ids.exact)
        rebind_attached_agents(previous, store, old_name, name, event_ids)
        _rebind_running_subagents(agent, store)
    if store is not None and previous is not None:
        stage_live_compact_state(agent, store, name)
    agent.attach_session_store(store)


def _rebind_running_subagents(agent: Any, store: SessionStore | None) -> None:
    manager = getattr(agent, "subagent_manager", None)
    for job in list(getattr(manager, "_jobs", {}).values()):
        subagent = getattr(job, "subagent", None)
        if getattr(subagent, "_session_store", None) is not None:
            subagent._session_store = store
            subagent._parent_name = manager._parent_name


def _remap_live_references(agent: Any, ids: EventIdMap) -> None:
    cutoff = getattr(agent, "_context_cutoff_event_id", 0)
    if type(cutoff) is int and cutoff:
        agent._context_cutoff_event_id = ids.through(cutoff)
    conversation = getattr(getattr(agent, "controller", None), "conversation", None)
    for message in conversation.get_messages() if conversation is not None else ():
        if getattr(message, "metadata", None):
            message.metadata = remap_references(message.metadata, ids)
    manager = getattr(agent, "compact_manager", None)
    pending = getattr(manager, "_pending_metadata", None)
    if isinstance(pending, dict):
        pending.update(remap_references(pending, ids))
