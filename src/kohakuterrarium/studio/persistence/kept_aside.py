"""Bring sessions up to date that were closed while their file took nothing."""

from kohakuterrarium.errors import SessionLockedError
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.vault.aside import kept_aside
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


def bring_back_kept() -> None:
    """Write what was kept aside to the sessions that are there (blocking)."""
    for kept in kept_aside():
        if not kept.session.is_file():
            logger.warning(
                "The session of kept messages is not there",
                path=str(kept.session),
                kept=str(kept.file),
            )
            continue
        try:
            # A store takes it in when it opens.
            store = SessionStore(kept.session, writer_lock=True)
            store.close(update_status=False)
        except SessionLockedError:
            logger.info("Session in use has kept messages", path=str(kept.session))
        except Exception as error:
            logger.warning(
                "Kept messages wait on", path=str(kept.session), error=str(error)
            )
