"""Bring a session up to date that was closed while its file took nothing."""

from pathlib import Path

from kohakuterrarium.errors import SessionLockedError
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.vault.aside import waits_for
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


def bring_up_to_date(path: Path) -> None:
    """Write what was kept aside for the session at ``path`` to its file (blocking)."""
    if not waits_for(path):
        return
    try:
        # A store takes it in when it opens.
        SessionStore(path, writer_lock=True).close(update_status=False)
    except SessionLockedError:
        logger.info("Session in use has kept messages", path=str(path))
    except Exception as error:  # noqa: BLE001 - whoever opens it next tries again
        logger.warning("Kept messages wait on", path=str(path), error=str(error))


__all__ = ["bring_up_to_date"]
