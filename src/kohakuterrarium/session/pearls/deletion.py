"""Delete one pearl of a session: its versions go, the record of making it stays."""

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from kohakuterrarium.core.slips.saved import drop_slips, leave_slip, saved_rows
from kohakuterrarium.errors import NotFoundError
from kohakuterrarium.session.machines.holder import HIDDEN_PEARLS
from kohakuterrarium.session.pearls.fold import gone_pearls
from kohakuterrarium.session.pearls.written import write_out
from kohakuterrarium.session.pearls.read import (
    can_return,
    events_of,
    every_pearl,
    hidden_pearls,
    recorded_version,
    session_agents,
)
from kohakuterrarium.session.pearls.record import (
    EVENT_TYPE,
    deletion_of,
    own_file,
    return_of,
)
from kohakuterrarium.session.pearls.told import (
    NOTED_BY,
    deletion_slip,
    return_slip,
    tells_deletion,
)
from kohakuterrarium.llm.media.stored import (
    FileState,
    deleted_state,
    state,
    was_deleted,
)
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


@dataclass(frozen=True)
class PearlDeletion:
    """What the session records of a deletion, and the files that go with it.

    ``recorded`` says that the session has the record already.
    """

    record: dict[str, Any]
    files: tuple[str, ...]
    recorded: bool = False


def deletion_in(
    store: Any, agent: str, pearl_id: str, version_id: str = ""
) -> PearlDeletion:
    """What deleting ``agent``'s pearl means on every branch (requires blocking).

    A file that another pearl shows stays, and so does a picture that belongs to a
    message of the chat. The deletion ``version_id`` that was recorded and not carried
    to its end is found again.
    """
    pearl, elsewhere = None, set()
    for name in session_agents(store, agent):
        for one in every_pearl(store, name):
            if (name, one["pearl_id"]) == (agent, pearl_id):
                pearl = one
            elif not one["inherited"]:
                elsewhere.update(version["artifact"] for version in one["versions"])
    begun = None
    if pearl is not None:
        artifacts = {version["artifact"] for version in pearl["versions"]}
        what = pearl["kind"], pearl["title"], artifacts, version_id
        record = deletion_of(pearl_id, *what)
    else:
        begun = recorded_version(store, agent, version_id) if version_id else None
        if begun is None:
            raise NotFoundError("This pearl is not in the session.")
        artifacts, record = set(begun["artifacts"]), begun
    files = sorted(name for name in artifacts - elsewhere if own_file(name))
    return PearlDeletion(record, tuple(files), begun is not None)


def delete_files(
    store: Any, files: Iterable[str], known: Mapping[str, Any] | None = None
) -> None:
    """Delete the content files of a deleted pearl (requires blocking).

    Their content is kept aside for :func:`return_in`.
    ``known`` are the states they had on the machine that deleted them first.
    """
    for name in files:
        try:
            was = (known or {}).get(name)
            store.delete_artifact(name, FileState(*was) if was else None, keep=True)
        except (OSError, ValueError) as exc:
            logger.warning("Pearl file not deleted", artifact=name, error=str(exc))


def delete_saved_pearl(
    store: Any, agent: str, pearl_id: str, version_id: str = ""
) -> None:
    """Delete a pearl of a creature that does not run (requires blocking).

    The creature reads of it with its next message.
    """
    found = deletion_in(store, agent, pearl_id, version_id)
    _record(store, agent, found.record, recorded=found.recorded)
    write_out(store)
    delete_files(store, found.files)


def return_in(
    store: Any, agent: str, pearl_id: str, version_id: str
) -> dict[str, Any] | None:
    """Put the files of ``agent``'s deleted pearl back (requires blocking).

    Returns the record that brings the pearl back, None when it is not deleted.
    """
    events = events_of(store, agent)
    pearl = gone_pearls(events).get(pearl_id)
    if pearl is None or not any(version_id in one["ids"] for one in pearl["versions"]):
        return None
    if not can_return(store, pearl):
        raise NotFoundError("The content of this pearl is not kept any more.")
    for name in {version["artifact"] for version in pearl["versions"]}:
        store.return_artifact(name)
    return return_of(pearl_id, pearl["kind"], pearl["title"])


def return_saved_pearl(store: Any, agent: str, pearl_id: str, version_id: str) -> bool:
    """:func:`return_in` for a creature that does not run; whether it was deleted.

    The creature reads of it with its next message, unless it never read of the
    deletion (requires blocking).
    """
    record = return_in(store, agent, pearl_id, version_id)
    if record is None:
        return False
    store.append_event(agent, EVENT_TYPE, record)
    if any(
        row.get("key") == pearl_id and tells_deletion(row)
        for row in saved_rows(store, agent)
    ):
        drop_slips(store, agent, pearl_id, NOTED_BY)
    else:
        leave_slip(store, agent, return_slip(record), instead_of=NOTED_BY)
    return True


def _record(
    store: Any, agent: str, record: dict[str, Any], *, recorded: bool = False
) -> None:
    if not recorded:
        store.append_event(agent, EVENT_TYPE, record)
    if record["kind"] == "page":
        store.append_event(agent, "widget_close", {"widget_id": record["pearl_id"]})
    leave_slip(store, agent, deletion_slip(record), instead_of=NOTED_BY)


def hide_pearl(store: Any, agent: str, pearl_id: str, version_id: str) -> None:
    """Delete a pearl from a copy that only its machine writes (requires blocking).

    The files go; the pearl reads as deleted until that machine's record arrives.
    """
    found = deletion_in(store, agent, pearl_id, version_id)
    if not found.recorded:
        _hide(store, agent, found.record)
    delete_files(store, found.files)


def _hide(store: Any, agent: str, record: dict[str, Any]) -> None:
    row = {**record, "type": EVENT_TYPE, "creature": agent}
    store.meta[HIDDEN_PEARLS] = [*hidden_pearls(store), row]


def deletion_made(store: Any, agent: str, version_id: str) -> dict[str, Any] | None:
    """What this file recorded under ``version_id``, for a copy (requires blocking).

    ``files`` are the states of the content files that went, by name.
    """
    record = recorded_version(store, agent, version_id)
    if record is None:
        return None
    folder = store.artifacts_dir
    gone = [name for name in record["artifacts"] if was_deleted(folder, name)]
    return {
        **{key: record[key] for key in ("kind", "title", "artifacts")},
        "files": {name: deleted_state(folder, name) for name in gone},
    }


def follow_deletion(
    store: Any,
    agent: str,
    pearl_id: str,
    version_id: str,
    made: Mapping[str, Any] | None,
) -> None:
    """Delete a pearl from the copy of a session that runs on another machine (blocking).

    ``made`` is what :func:`deletion_made` said there, None when it is not known.
    """
    recorded = recorded_version(store, agent, version_id) is not None
    if made is not None:
        if not recorded:
            told = (made["kind"], made["title"], made["artifacts"], version_id)
            _hide(store, agent, deletion_of(pearl_id, *told))
        gone = [n for n, was in made["files"].items() if not _made_again(store, n, was)]
        delete_files(store, gone, made["files"])
    elif not recorded:
        try:
            hide_pearl(store, agent, pearl_id, version_id)
        except NotFoundError:
            # What was made of it is still on its way.
            _hide(store, agent, deletion_of(pearl_id, "doc", "", (), version_id))


def _made_again(store: Any, name: str, was: Sequence[int] | None) -> bool:
    """Whether the copy already has what was written after the deletion of ``was``."""
    try:
        here = state(store.artifacts_dir / name)
    except OSError:
        return False
    return was is not None and here.modified > FileState(*was).modified


def show_hidden(store: Any, version_id: str) -> None:
    """Take back what :func:`hide_pearl` said, but for the files (requires blocking)."""
    left = [row for row in hidden_pearls(store) if row["version_id"] != version_id]
    store.meta[HIDDEN_PEARLS] = left


def hidden_record(row: dict[str, Any]) -> dict[str, Any]:
    """The record of the deletion that a hidden pearl's ``row`` stands for."""
    return {key: row[key] for key in row if key not in ("type", "creature")}


def record_hidden(store: Any) -> None:
    """Record what was hidden in a copy that goes on by itself (requires blocking)."""
    if not store.meta.get(HIDDEN_PEARLS):
        return
    for row in hidden_pearls(store):
        _record(store, row["creature"], hidden_record(row))
    del store.meta[HIDDEN_PEARLS]


__all__ = [
    "PearlDeletion",
    "delete_files",
    "delete_saved_pearl",
    "deletion_in",
    "deletion_made",
    "follow_deletion",
    "hidden_record",
    "hide_pearl",
    "record_hidden",
    "return_in",
    "return_saved_pearl",
    "show_hidden",
]
