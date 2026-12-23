"""Delete one pearl of a session: its versions go, the record of making it stays."""

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from kohakuterrarium.core.slips.saved import leave_slip
from kohakuterrarium.errors import NotFoundError
from kohakuterrarium.session.machines import HIDDEN_PEARLS
from kohakuterrarium.session.pearls.read import (
    every_pearl,
    hidden_pearls,
    session_agents,
)
from kohakuterrarium.session.pearls.record import EVENT_TYPE, deletion_of, own_file
from kohakuterrarium.session.pearls.told import NOTED_BY, deletion_slip
from kohakuterrarium.session.readonly.metadata import read_session_meta
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


@dataclass(frozen=True)
class PearlDeletion:
    """What the session records of a deletion, and the files that go with it."""

    record: dict[str, Any]
    files: tuple[str, ...]


def deletion_in(
    store: Any, agent: str, pearl_id: str, version_id: str = ""
) -> PearlDeletion:
    """What deleting ``agent``'s pearl means on every branch (requires blocking).

    A file that another pearl shows stays, and so does a picture that belongs to a
    message of the chat.
    """
    pearl, elsewhere = None, set()
    for name in session_agents(store, agent):
        for one in every_pearl(store, name):
            if (name, one["pearl_id"]) == (agent, pearl_id):
                pearl = one
            else:
                elsewhere.update(version["artifact"] for version in one["versions"])
    if pearl is None:
        raise NotFoundError("This pearl is not in the session.")
    artifacts = {version["artifact"] for version in pearl["versions"]}
    record = deletion_of(pearl_id, pearl["kind"], pearl["title"], artifacts, version_id)
    files = sorted(name for name in artifacts - elsewhere if own_file(name))
    return PearlDeletion(record, tuple(files))


def delete_files(store: Any, files: tuple[str, ...]) -> None:
    """Delete the content files of a deleted pearl (requires blocking)."""
    for name in files:
        try:
            store.delete_artifact(name)
        except (OSError, ValueError) as exc:
            logger.warning("Pearl file not deleted", artifact=name, error=str(exc))


def delete_saved_pearl(
    store: Any, agent: str, pearl_id: str, version_id: str = ""
) -> None:
    """Delete a pearl of a creature that does not run (requires blocking).

    The creature reads of it with its next message.
    """
    found = deletion_in(store, agent, pearl_id, version_id)
    _record(store, agent, found.record)
    delete_files(store, found.files)


def _record(store: Any, agent: str, record: dict[str, Any]) -> None:
    store.append_event(agent, EVENT_TYPE, record)
    if record["kind"] == "page":
        store.append_event(agent, "widget_close", {"widget_id": record["pearl_id"]})
    leave_slip(store, agent, deletion_slip(record), instead_of=NOTED_BY)


def hide_pearl(store: Any, agent: str, pearl_id: str, version_id: str) -> None:
    """Delete a pearl from a copy that only its machine writes (requires blocking).

    The files go; the pearl reads as deleted until that machine's record arrives.
    """
    found = deletion_in(store, agent, pearl_id, version_id)
    row = {**found.record, "type": EVENT_TYPE, "creature": agent}
    store.meta[HIDDEN_PEARLS] = [*hidden_pearls(store), row]
    delete_files(store, found.files)


def show_hidden(store: Any, version_id: str) -> None:
    """Take back what :func:`hide_pearl` said, but for the files (requires blocking)."""
    left = [row for row in hidden_pearls(store) if row["version_id"] != version_id]
    store.meta[HIDDEN_PEARLS] = left


def record_hidden(store: Any) -> None:
    """Record what was hidden in a copy that goes on by itself (requires blocking)."""
    if not store.meta.get(HIDDEN_PEARLS):
        return
    for row in hidden_pearls(store):
        record = {k: v for k, v in row.items() if k not in ("type", "creature")}
        _record(store, row["creature"], record)
    del store.meta[HIDDEN_PEARLS]


def record_hidden_in(path: Path) -> None:
    """:func:`record_hidden` for a file that nobody has open, if there is one."""
    if not path.is_file():
        return
    if not read_session_meta(path, keys=(HIDDEN_PEARLS,)).get(HIDDEN_PEARLS):
        return
    store = SessionStore(path)
    try:
        record_hidden(store)
    finally:
        store.close(update_status=False)


__all__ = [
    "PearlDeletion",
    "delete_files",
    "delete_saved_pearl",
    "deletion_in",
    "hide_pearl",
    "record_hidden",
    "record_hidden_in",
    "show_hidden",
]
