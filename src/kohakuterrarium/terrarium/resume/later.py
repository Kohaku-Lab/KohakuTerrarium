"""Channel messages that waited to be read later when a session was closed or cut off."""

from pathlib import Path
from typing import TYPE_CHECKING, Any

from kohakuterrarium.core.events import LATER, EventType, TriggerEvent
from kohakuterrarium.core.incoming.pending import PENDING_ID_KEY
from kohakuterrarium.modules.trigger.channel import ChannelTrigger
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.unread_mail import left_unread
from kohakuterrarium.terrarium.creature.naming import record_key

if TYPE_CHECKING:
    from kohakuterrarium.terrarium.engine.engine import Terrarium


def left_for_later(path: Path) -> dict[str, list[dict[str, Any]]]:
    """``agent → its messages for later`` in a saved session (requires blocking)."""
    store = SessionStore.open_readonly(path)
    try:
        agents = store.meta.get("agents") or []
        found = {
            agent: [row for row in left_unread(store, agent) if row.get(LATER)]
            for agent in agents
        }
    finally:
        store.close(update_status=False)
    return {agent: rows for agent, rows in found.items() if rows}


async def wait_again(
    engine: "Terrarium", graph_id: str, left: dict[str, list[dict[str, Any]]]
) -> None:
    """Have the messages of ``left`` wait for their creatures as before. They open no
    turn before something else has or a new one comes, or until ``reads_later.go_on``.
    """
    store = engine._session_stores.get(graph_id)
    for creature in list(engine._creatures.values()):
        rows = left.get(record_key(creature))
        if creature.graph_id != graph_id or not rows:
            continue
        events = [await _event_of(creature, store, row) for row in rows]
        # All in one step: the file holds what waits, and one alone would replace all.
        with creature.agent.reads_later.rest():
            for event in events:
                creature.agent.post_event(event)


async def _event_of(creature: Any, store: Any, row: dict[str, Any]) -> TriggerEvent:
    """The event of a message, from the record of its channel where that has it."""
    channel, found = row["channel"], None
    if store is not None:
        found = await store.run(store.find_channel_message, channel, row["message_id"])
    trigger = creature.agent.trigger_manager._triggers.get(
        f"channel_{record_key(creature)}_{channel}"
    )
    if found is not None and isinstance(trigger, ChannelTrigger):
        event = trigger.recorded_event(found[1])
    else:
        event = TriggerEvent(type=EventType.CHANNEL_MESSAGE, content=row["text"])
        event.prompt_override = row["text"]
        event.context = {key: row[key] for key in ("sender", "channel", "message_id")}
    event.context |= {LATER: True, PENDING_ID_KEY: row["id"]}
    return event


__all__ = ["left_for_later", "wait_again"]
