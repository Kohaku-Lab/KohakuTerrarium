"""Write turns back into the log of a session whose saved conversation has more."""

from contextlib import suppress
from typing import Any

from kohakuterrarium.session.history.message_events import events_of_message
from kohakuterrarium.session.store.records.conversation.lines import LineLostError
from kohakuterrarium.session.store.records.conversation.snapshot import (
    forget_conversation,
    load_records,
    saved_agents,
)
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

Pair = tuple[int, int]


def write_missing_turns(store: Any) -> None:
    """Add the turns that only the saved conversations still have, for each creature.

    A resume trusts the log and leaves out a conversation that goes beyond it.
    """
    for agent in saved_agents(store):
        newest = _newest(store, agent)
        if newest is None:
            continue
        path = [(turn, branch) for turn, branch in newest["path"]]
        logged = {
            (event.get("turn_index"), event.get("branch_id"))
            for event in store.get_events(agent)
        }
        missing = [pair for pair in path if pair not in logged]
        if not missing or path[-1] in logged:
            continue
        for pair, message in _by_turn(newest["messages"], path):
            if pair in missing:
                _write(store, agent, message, pair, path[: path.index(pair)])
        # Its place in the log is no longer true; it is made again from the log.
        forget_conversation(store, agent)
        logger.warning("Turns written back", agent=agent, turns=len(missing))


def _newest(store: Any, agent: str) -> dict[str, Any] | None:
    """The newest saved conversation of ``agent`` that stands in a turn."""
    with suppress(LineLostError):
        if (line := store.lines.read(agent)) is not None:
            found = {"path": line.row["path"], "messages": line.messages}
            return found if found["path"] else None
    records = load_records(store, agent)
    return max(records, key=lambda record: record["watermark"], default=None)


def _by_turn(messages: list[dict], path: list[Pair]) -> list[tuple[Pair, dict]]:
    """Each message with the turn it belongs to; a summary goes to the first one named."""
    turns = dict(path)
    found: list[tuple[Pair | None, dict]] = []
    now: Pair | None = None
    for message in messages:
        if message.get("role") == "system":
            continue
        turn = (message.get("metadata") or {}).get("turn_index")
        if message.get("role") == "user" and turn in turns:
            now = (turn, turns[turn])
        found.append((now, message))
    first = next((pair for pair, _ in found if pair is not None), path[-1])
    return [(pair or first, message) for pair, message in found]


def _write(
    store: Any, agent: str, message: dict, pair: Pair, before: list[Pair]
) -> None:
    for kind, data in events_of_message(message):
        store.append_event(
            agent,
            kind,
            {**data, "from_conversation": True},
            turn_index=pair[0],
            spawned_in_turn=pair[0],
            branch_id=pair[1],
            parent_branch_path=before,
        )
