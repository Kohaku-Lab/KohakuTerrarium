"""Which saved sessions a user has pinned or put away, kept beside the projects.

In the projects file: ``"sessions": {name: {"pinned": true, "hidden": true}}`` with the
flags that are set. A session that the list shows as several parts, one on each
machine, has its marks under the name of every part.
"""

from collections.abc import Collection, Iterable, Mapping
from dataclasses import dataclass
from typing import Any

from kohakuterrarium.errors import InvalidRequestError, ProjectsFileError
from kohakuterrarium.studio.persistence.projects.store import (
    projects_path,
    read_document,
    update_document,
)
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

MARKS_KEY = "sessions"
FLAGS = ("pinned", "hidden")


@dataclass(frozen=True)
class SessionMarks:
    """The names of the sessions that are pinned, and of those put away."""

    pinned: frozenset[str] = frozenset()
    hidden: frozenset[str] = frozenset()

    def to_public(self) -> dict[str, list[str]]:
        """The API form, in one order whatever was marked first."""
        return {"pinned": sorted(self.pinned), "hidden": sorted(self.hidden)}


def _records(document: Mapping[str, Any], user_id: int | None) -> dict[str, Any]:
    records = document.get(MARKS_KEY)
    if records is None:
        return {}
    if not isinstance(records, dict):
        path = str(projects_path(user_id))
        raise ProjectsFileError(
            f"Projects file has no {MARKS_KEY!r} object: {path}", path=path
        )
    return records


def marks_in(document: Mapping[str, Any], user_id: int | None = None) -> SessionMarks:
    """The marks that a projects document has."""
    records = _records(document, user_id)
    pinned, hidden = (
        frozenset(
            name
            for name, record in records.items()
            if isinstance(record, dict) and record.get(flag)
        )
        for flag in FLAGS
    )
    return SessionMarks(pinned, hidden)


def session_marks(user_id: int | None = None, *, strict: bool = True) -> SessionMarks:
    """The user's marks; without ``strict`` an unreadable file has none."""
    try:
        return marks_in(read_document(user_id), user_id)
    except ProjectsFileError as exc:
        if strict:
            raise
        logger.warning("Marks of sessions ignored", error=str(exc), path=exc.path)
        return SessionMarks()


def mark_sessions(
    names: Iterable[str], changes: Mapping[str, bool], *, user_id: int | None = None
) -> SessionMarks:
    """Set or take off ``pinned`` and ``hidden`` of the sessions ``names``."""
    unknown = sorted(set(changes) - set(FLAGS))
    if unknown:
        raise InvalidRequestError(f"Unknown marks: {', '.join(unknown)}")

    def mutate(document: dict[str, Any]) -> SessionMarks:
        records = dict(_records(document, user_id))
        for name in dict.fromkeys(names):
            known = records.pop(name, None)
            record = {**(known if isinstance(known, dict) else {}), **changes}
            if record := {key: value for key, value in record.items() if value}:
                records[name] = record
        document[MARKS_KEY] = records
        return marks_in(document, user_id)

    return update_document(mutate, user_id=user_id)


def forget_marks(names: Collection[str], *, user_id: int | None = None) -> None:
    """Take every mark off sessions that are gone."""
    marks = session_marks(user_id, strict=False)
    if (marks.pinned | marks.hidden).intersection(names):
        mark_sessions(names, dict.fromkeys(FLAGS, False), user_id=user_id)


def out_of_sight(
    hidden: Collection[str], rows: Iterable[Mapping[str, Any]], running: Collection[str]
) -> frozenset[str]:
    """The sessions put away that a list leaves out, of its ``rows``.

    One that runs, in any of its parts, and one with a question to the user is shown
    while it does.
    """
    running = frozenset(running)
    in_sight = {
        row["name"]
        for row in rows
        if row.get("questions")
        or running.intersection(part["name"] for part in row.get("parts") or ())
    }
    return frozenset(hidden) - in_sight - running


__all__ = [
    "SessionMarks",
    "forget_marks",
    "mark_sessions",
    "marks_in",
    "out_of_sight",
    "session_marks",
]
