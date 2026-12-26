"""Give the conversations of a session their rows."""

from kohakuterrarium.session.conversation.older.rows import line_before_rows
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.records.conversation.snapshot import (
    forget_whole,
    saved_agents,
    unreadable_rows,
)
from kohakuterrarium.session.vault.lenient import is_damage
from kohakuterrarium.session.vault.library import KohakuVaultError
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.progress import report_progress

logger = get_logger(__name__)


def give_rows(store: SessionStore) -> list[str]:
    """Replace every conversation that ``store`` has in one piece by its rows.

    Returns the creatures whose conversation could not be read in full.
    """
    saved = saved_agents(store)
    changed = []
    for agent in dict.fromkeys([*saved, *(store.meta.get("agents") or ())]):
        report_progress("migrating")
        if store.lines.last(agent):
            continue
        try:
            line_before_rows(store, agent, store.get_events(agent))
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
    for agent in saved:
        forget_whole(store.state, store.conversation, agent)
    return changed


__all__ = ["give_rows"]
