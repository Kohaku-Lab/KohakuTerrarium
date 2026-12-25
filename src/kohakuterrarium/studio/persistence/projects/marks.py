"""Which saved sessions a user has pinned or put away, kept beside the projects.

In the projects file: ``"sessions": {name: {"pinned": true, "hidden": true}}`` with the
flags that are set. A session that the list shows as several parts, one on each
machine, has its marks under the name of every part.
"""

from collections.abc import Collection, Iterable, Mapping
from dataclasses import dataclass
from typing import Any, Protocol

from kohakuterrarium.errors import (
    ConflictError,
    InvalidRequestError,
    ProjectsFileError,
)
from kohakuterrarium.studio.persistence.projects.store import (
    projects_path,
    read_document,
    update_document,
)
from kohakuterrarium.studio.persistence.session_index.folding import merged_homes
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
        return marks_in(read_document(user_id, to_show=True), user_id)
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


class Listed(Protocol):
    """The rows of a list of sessions."""

    def rows(self) -> Iterable[dict[str, Any]]:
        """All rows as they are stored."""

    def any_merged(self, names: Collection[str]) -> bool:
        """Whether one of ``names`` was merged into another session."""


def marks_now(index: Listed, user_id: int | None = None) -> SessionMarks:
    """The user's marks for the sessions of ``index``, those of merged ones moved.

    A pin goes to the session that it is listed as since, which keeps its own marks.
    """
    marks = session_marks(user_id, strict=False)
    marked = marks.pinned | marks.hidden
    if not marked or not index.any_merged(marked):
        return marks
    if not (homes := merged_homes(marked, index.rows())):
        return marks

    def move(document: dict[str, Any]) -> SessionMarks:
        records = dict(_records(document, user_id))
        for name, home in homes.items():
            record = records.pop(name, None)
            if isinstance(record, dict) and record.get("pinned"):
                for one in home:
                    records[one] = {**(records.get(one) or {}), "pinned": True}
        document[MARKS_KEY] = records
        return marks_in(document, user_id)

    try:
        return update_document(move, user_id=user_id)
    except (ConflictError, OSError, ProjectsFileError) as exc:
        logger.warning("Marks of merged sessions not moved", error=str(exc))
        return marks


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
    "marks_now",
    "out_of_sight",
    "session_marks",
]
