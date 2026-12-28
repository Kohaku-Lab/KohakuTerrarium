"""Move a live agent from one session store to the copy of its session."""

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

from kohakuterrarium.core.agent.history.compact import stage_live_compact_state
from kohakuterrarium.llm.message import changed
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
    if None not in (store, previous) and previous is not store:
        old_name = previous_key or name
        ids = event_ids.get(old_name) or EventIdMap()
        with _unrecorded(agent):
            _remap_live_references(agent, ids)
            output = getattr(agent, "_session_output", None)
            if output is not None:
                output.rebind(store, ids.exact)
                output.line_renumbered()
        rebind_attached_agents(previous, store, old_name, name, event_ids)
    if store is not None and previous is not None:
        stage_live_compact_state(agent, store, name)
    agent.attach_session_store(store)


@contextmanager
def _unrecorded(agent: Any) -> Iterator[None]:
    """No row tells what becomes of the conversation inside: those of the copy have it."""
    conversation = getattr(getattr(agent, "controller", None), "conversation", None)
    if conversation is None:
        yield
        return
    watcher = conversation.watcher
    conversation.watch(None)
    try:
        yield
    finally:
        conversation.watch(watcher)


def _remap_live_references(agent: Any, ids: EventIdMap) -> None:
    cutoff = getattr(agent, "_context_cutoff_event_id", 0)
    if type(cutoff) is int and cutoff:
        agent._context_cutoff_event_id = ids.through(cutoff)
    conversation = getattr(getattr(agent, "controller", None), "conversation", None)
    if conversation is not None:
        messages = conversation.get_messages()
        known = [remap_references(one.metadata, ids) for one in messages]
        conversation.replace(
            {at: changed(messages[at], metadata=new) for at, new in enumerate(known)}
        )
    manager = getattr(agent, "compact_manager", None)
    if manager is not None:
        manager.renumber(lambda metadata: remap_references(metadata, ids))
