"""Bring sessions up to date that were closed while their file took nothing."""

from kohakuterrarium.session.resume.kept import bring_up_to_date
from kohakuterrarium.session.vault.aside import kept_aside
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


def bring_back_kept() -> None:
    """Write what was kept aside to the sessions that are there (blocking)."""
    for kept in kept_aside():
        if kept.session.is_file():
            bring_up_to_date(kept.session)
            continue
        logger.warning(
            "The session of kept messages is not there",
            path=str(kept.session),
            kept=str(kept.file),
            whole=kept.whole,
        )
