"""Give the conversations of a session their rows."""

from collections.abc import Callable
from functools import partial

import kohakuterrarium.session.migrations.converting as converting
from kohakuterrarium.session.conversation.older.runs import runs_before_rows
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.records.conversation.snapshot import (
    forget_whole,
    saved_agents,
    unreadable_rows,
)
from kohakuterrarium.session.vault.lenient import is_damage
from kohakuterrarium.session.vault.library import KohakuVaultError
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.progress import counted_work

logger = get_logger(__name__)

line_from_log = deferred(
    "kohakuterrarium.session.conversation.older.rows:line_from_log"
)


def _teller(creatures: int) -> Callable[[int, float], None]:
    """Tells of each hundredth of the work on all ``creatures`` that is over.

    It is told how many of them are done, and the share of the next one.
    """
    told = 0

    def tell(done: int, share: float) -> None:
        nonlocal told
        if (now := int(100 * (done + share) / creatures)) > told:
            told = now
            converting.tell(converting.CONVERSATIONS, told / 100)

    return tell


def give_rows(store: SessionStore) -> list[str]:
    """Replace every conversation that ``store`` has in one piece by its rows, those of
    sub-agents too.

    Returns the creatures whose conversation could not be read in full.
    """
    saved = saved_agents(store)
    changed = []
    agents = list(dict.fromkeys([*saved, *(store.meta.get("agents") or ())]))
    tell = _teller(len(agents))
    for done, agent in enumerate(agents):
        tell(done, 0)
        if store.lines.last(agent):
            continue
        try:
            with counted_work(partial(tell, done)):
                line_from_log(store, agent)
        except Exception as error:
            if isinstance(error, (OSError, KohakuVaultError)) and not is_damage(error):
                # A full disk or a busy file says nothing about the conversation.
                raise
            logger.warning(
                "Conversation not converted",
                agent=agent,
                error=str(error),
                exc_info=True,
            )
            store.lines.remove(agent)
            changed.append(agent)
            continue
        if unreadable_rows(store, agent):
            changed.append(agent)
    if agents:
        tell(len(agents), 0)
    runs_before_rows(store)
    for agent in saved:
        forget_whole(store.state, store.conversation, agent)
    return changed


__all__ = ["give_rows"]
