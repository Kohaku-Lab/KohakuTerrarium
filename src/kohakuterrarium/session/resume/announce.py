"""Tells the user that a resume writes a new session file."""

from pathlib import Path

from kohakuterrarium.session.migrations import (
    MAX_SUPPORTED_VERSION,
    discover_versions,
    path_for_version,
)
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


def announce_migration_if_needed(path: Path) -> None:
    """Announce when resume will create a migrated session file.

    Migration remains the responsibility of the session resume layer; this
    function only makes the additional versioned file visible to the user.
    """
    candidates = discover_versions(path)
    if not candidates:
        return
    best_version, best_path = candidates[0]
    if best_version >= MAX_SUPPORTED_VERSION:
        return
    target = path_for_version(best_path, MAX_SUPPORTED_VERSION)
    logger.info(
        "Upgrading session format",
        source=str(best_path),
        source_version=best_version,
        target=str(target),
        target_version=MAX_SUPPORTED_VERSION,
    )
    print(
        f"[session.migration] upgrading {best_path.name} -> {target.name}",
    )
