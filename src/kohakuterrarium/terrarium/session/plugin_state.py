"""Transfer creature-owned plugin state between topology session stores."""

from collections.abc import Iterable, Mapping

from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.records.plugin_state import plugin_state_prefix
from kohakuterrarium.session.vault.io import key_text, read_prefix, scan_keys
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


def copy_plugin_state(
    source: SessionStore,
    destination: SessionStore,
    names: Iterable[str],
    previous: Mapping[str, str] | None = None,
) -> None:
    """Replace each moving creature's state with its source values.

    ``previous`` maps a name to the one its state has in ``source``. The others are
    still copied when that of one creature cannot be; then the failure is raised.
    """
    if source is destination:
        return
    failed: Exception | None = None
    for name in names:
        prefix = plugin_state_prefix(name)
        try:
            old = plugin_state_prefix((previous or {}).get(name, name))
            rows = {
                prefix + key_text(key)[len(old) :]: value
                for key, value in read_prefix(source.state, old, strict=True)
            }
            stale = [
                key
                for key in scan_keys(destination.state, prefix)
                if key_text(key) not in rows
            ]
            if rows:
                destination.state.put_many(list(rows.items()))
            for key in stale:
                destination.state.delete(key)
        except Exception as exc:
            failed = exc
            logger.warning(
                "Failed to migrate creature plugin state",
                creature=name,
                source=str(source.path),
                destination=str(destination.path),
                exc_info=True,
            )
    if failed is not None:
        raise failed
