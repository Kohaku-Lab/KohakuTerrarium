"""What became of sessions that somebody knows by their ids."""

from collections.abc import Collection, Iterable, Mapping
from pathlib import Path
from typing import Any

from kohakuterrarium.modules.plugin.creature import DELETED, SAVED
from kohakuterrarium.session.given import given_in
from kohakuterrarium.session.own.seals import whose
from kohakuterrarium.session.readonly.metadata import read_session_meta
from kohakuterrarium.studio.persistence.deleted import deleted_among
from kohakuterrarium.studio.persistence.projects.marks import session_marks
from kohakuterrarium.studio.persistence.recently_deleted.putting import (
    deleted_in,
    ids_of,
)
from kohakuterrarium.studio.persistence.session_index import SessionIndex
from kohakuterrarium.studio.persistence.session_index.current import current_index
from kohakuterrarium.studio.persistence.session_index.folding import (
    merged_homes,
    names_of,
)
from kohakuterrarium.studio.persistence.store import session_targets_of
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

Row = dict[str, Any]


def known_sessions(
    folders: Iterable[Path], session_ids: Collection[str]
) -> dict[str, Row]:
    """How each session stands that is, or was, in one of ``folders`` (blocking).

    A row has its ``state``, whether the user has it ``hidden``, and who else it was
    ``given_by``. One that was deleted and can still come back is saved and hidden. A
    session that was joined to others, or divided, is saved for as long
    as one with its content is. One without a row is not known here.
    """
    found: dict[str, Row] = {}
    for folder in dict.fromkeys(folders):
        left = [one for one in session_ids if found.get(one, {}).get("state") != SAVED]
        if left and folder.is_dir():
            found |= _known_in(folder, left)
    return found


def _known_in(folder: Path, session_ids: Collection[str]) -> dict[str, Row]:
    gone = deleted_among(folder, session_ids)
    found = {one: _row(DELETED) for one in gone}
    aside = {one for entry in deleted_in(folder) for one in ids_of(entry)}
    index, rows = _listed(folder)
    owner = whose(folder)
    hidden = session_marks(int(owner) if owner else None, strict=False).hidden
    for one in session_ids:
        if holders := _holders(one, index, rows):
            names = [row["name"] for row in holders]
            homes = merged_homes(names, rows)
            found[one] = _row(
                SAVED,
                # Put away is one of which no copy is in the list.
                hidden=all(
                    not hidden.isdisjoint(homes.get(name, (name,))) for name in names
                ),
                given_by=next(filter(None, map(_giver, holders)), ""),
            )
        elif files := session_targets_of(one, folder):
            found[one] = _row(
                SAVED, hidden=one in hidden, given_by=_giver(_meta(files[0], "given"))
            )
        elif one in aside:
            found[one] = _row(SAVED, hidden=True)
    return found


def _row(state: str, *, hidden: bool = False, given_by: str = "") -> Row:
    return {"state": state, "hidden": hidden, "given_by": given_by}


def _listed(folder: Path) -> tuple[SessionIndex | None, list[Row]]:
    """The index of ``folder`` and its rows, or none when it cannot be used."""
    try:
        index = current_index(folder)
        return index, index.stored()
    except Exception as error:  # noqa: BLE001 - the files still say what is there
        logger.warning("Session index not used", error=str(error), exc_info=True)
        return None, []


def _holders(session_id: str, index: SessionIndex | None, rows: list[Row]) -> list[Row]:
    """The row of a session, or those of the sessions that its content went into."""
    if own := [row for row in rows if session_id in names_of(row)]:
        return own
    # A fork names the session it was made from as well, and is one of its own.
    return [
        row
        for row in rows
        if session_id in ((row.get("kin") or {}).get("parents") or ())
        and session_id
        in (
            _meta(index.path_of(row["filename"]), "parent_session_ids").get(
                "parent_session_ids"
            )
            or ()
        )
    ]


def _meta(path: Path, key: str) -> Mapping[str, Any]:
    try:
        return read_session_meta(path, keys=(key,))
    except (
        Exception
    ) as error:  # noqa: BLE001 - a file that is damaged or was just deleted
        logger.info("A session does not say what it is", error=str(error))
        return {}


def _giver(row: Mapping[str, Any]) -> str:
    return str(given_in(row).get("by") or "")


__all__ = ["known_sessions"]
