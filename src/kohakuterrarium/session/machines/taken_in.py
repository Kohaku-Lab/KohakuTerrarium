"""Which messages of other machines a session has taken in last.

``state["taken_in"]`` = the ids of the messages. A machine sends a message again until it
hears that it arrived, also to the next process of the receiver, which knows it by this.
The list is written behind the messages themselves, and comes behind them into a copy of
the session on another machine too.
"""

from typing import Any

from kohakuterrarium.session.store.records.state_rows import TAKEN_IN_KEY
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# Of each sender only one message is on its way to a creature or a channel at a time.
REMEMBERED = 128


def _ids(store: Any) -> list[str]:
    return list(store.state.get(TAKEN_IN_KEY) or ())


def _add(store: Any, message_id: str) -> None:
    try:
        ids = [one for one in _ids(store) if one != message_id]
        store.state[TAKEN_IN_KEY] = [*ids, message_id][-REMEMBERED:]
    except Exception as exc:
        logger.warning("a message is not noted as taken in", error=str(exc))


def note_taken_in(store: Any, message_id: str) -> None:
    """Note a message in the file of the session that has just got it."""
    if message_id and store is not None and not store.closed:
        store.submit(_add, store, message_id)


async def was_taken_in(store: Any, message_id: str) -> bool:
    """Whether the session got this message before, in this process or an earlier one."""
    if not message_id or store is None or store.closed:
        return False
    try:
        return message_id in await store.run(_ids, store)
    except Exception as exc:
        logger.warning("not known whether a message was taken in", error=str(exc))
        return False


__all__ = ["note_taken_in", "was_taken_in"]
