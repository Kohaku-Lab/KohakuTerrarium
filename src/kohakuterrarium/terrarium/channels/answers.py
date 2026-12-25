"""Who answered a channel message in their own chat instead of the channel."""

from typing import TYPE_CHECKING, Any

from kohakuterrarium.session.conversation.continuation import selected_branch_view
from kohakuterrarium.terrarium.creature.naming import record_key

if TYPE_CHECKING:
    from kohakuterrarium.terrarium.engine.engine import Terrarium

ANSWERED_BY = "answered_by"


def _answered(store: Any, creature: Any, view: dict[int, int]) -> set[str]:
    digest = store.event_digest(record_key(creature))
    with store.digest_lock:
        return digest.answered_messages(view)


async def add_answers(
    engine: "Terrarium", graph_id: str, store: Any, rows: list[dict]
) -> None:
    """Give each message of ``rows`` the names of those who answered in their own chat.

    ``store`` is the session that the rows were read from.
    """
    by_id = {row["message_id"]: row for row in rows if row.get("message_id")}
    members = [one for one in engine.list_creatures() if one.graph_id == graph_id]
    for creature in sorted(members, key=lambda one: one.name) if by_id else ():
        view = selected_branch_view(creature.agent)
        answered = await store.run(_answered, store, creature, view)
        for message_id in answered & by_id.keys():
            by_id[message_id].setdefault(ANSWERED_BY, []).append(creature.name)


def take_answers(rows: list[dict]) -> dict[str, list[str]]:
    """Remove the names from ``rows`` and return them by message id."""
    taken = {row.get("message_id"): row.pop(ANSWERED_BY, None) for row in rows}
    return {message_id: names for message_id, names in taken.items() if names}


def put_answers(rows: list[dict], answers: dict[str, list[str]]) -> None:
    """Add names by message id to those that ``rows`` have."""
    for row in rows:
        if names := answers.get(row.get("message_id")):
            row[ANSWERED_BY] = list(dict.fromkeys([*row.get(ANSWERED_BY, []), *names]))


__all__ = ["add_answers", "put_answers", "take_answers"]
