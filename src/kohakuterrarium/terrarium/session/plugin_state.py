"""Transfer creature-owned plugin state between topology session stores."""

from collections.abc import Iterable

from kohakuterrarium.modules.plugin.base import plugin_state_prefix
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.vault.io import read_prefix, scan_keys
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


def copy_plugin_state(
    source: SessionStore, destination: SessionStore, names: Iterable[str]
) -> None:
    """Replace each moving creature's state with its source values."""
    if source is destination:
        return
    for name in names:
        prefix = plugin_state_prefix(name)
        try:
            rows = dict(read_prefix(source.state, prefix, strict=True))
            stale = [
                key for key in scan_keys(destination.state, prefix) if key not in rows
            ]
            if rows:
                destination.state.put_many(list(rows.items()))
            for key in stale:
                destination.state.delete(key)
        except Exception:
            logger.warning(
                "Failed to migrate creature plugin state",
                creature=name,
                source=str(source.path),
                destination=str(destination.path),
                exc_info=True,
            )
