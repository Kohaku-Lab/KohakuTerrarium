"""Delete one pearl of a session: its versions go, the record of making it stays."""

from dataclasses import dataclass
from typing import Any

from kohakuterrarium.core.slips.saved import leave_slip
from kohakuterrarium.errors import NotFoundError
from kohakuterrarium.session.pearls.read import every_pearl, session_agents
from kohakuterrarium.session.pearls.record import EVENT_TYPE, deletion_of, own_file
from kohakuterrarium.session.pearls.told import NOTED_BY, deletion_slip
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


@dataclass(frozen=True)
class PearlDeletion:
    """What the session records of a deletion, and the files that go with it."""

    record: dict[str, Any]
    files: tuple[str, ...]


def deletion_in(store: Any, agent: str, pearl_id: str) -> PearlDeletion:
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
    record = deletion_of(pearl_id, pearl["kind"], pearl["title"], artifacts)
    files = sorted(name for name in artifacts - elsewhere if own_file(name))
    return PearlDeletion(record, tuple(files))


def delete_files(store: Any, files: tuple[str, ...]) -> None:
    """Delete the content files of a deleted pearl (requires blocking)."""
    for name in files:
        try:
            store.delete_artifact(name)
        except (OSError, ValueError) as exc:
            logger.warning("Pearl file not deleted", artifact=name, error=str(exc))


def delete_saved_pearl(store: Any, agent: str, pearl_id: str) -> None:
    """Delete a pearl of a creature that does not run (requires blocking).

    The creature reads of it with its next message.
    """
    found = deletion_in(store, agent, pearl_id)
    record = found.record
    store.append_event(agent, EVENT_TYPE, record)
    if record["kind"] == "page":
        store.append_event(agent, "widget_close", {"widget_id": pearl_id})
    leave_slip(store, agent, deletion_slip(record), instead_of=NOTED_BY)
    delete_files(store, found.files)


__all__ = ["PearlDeletion", "delete_files", "delete_saved_pearl", "deletion_in"]
