"""The project of the folder in which a terminal stands, and the sessions that work in it."""

import os
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from kohakuterrarium.studio.persistence.listed.rows import Row, listed
from kohakuterrarium.studio.persistence.projects.membership import (
    Location,
    ProjectRoot,
    ProjectView,
)
from kohakuterrarium.studio.persistence.projects.ops import build_view
from kohakuterrarium.studio.persistence.session_index import open_session_index
from kohakuterrarium.studio.persistence.session_index.current import CurrentEntries
from kohakuterrarium.studio.persistence.session_index.folding import place_of_row
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


@dataclass(frozen=True)
class ProjectHere:
    """A project of ``view``, which says for every session where it belongs."""

    view: ProjectView
    root: ProjectRoot

    def has(self, row: Mapping[str, Any]) -> bool:
        """Whether a listed session works in it, or a part of its team on any machine."""
        if self.root.id in (row.get("also_in") or ()):
            return True
        parts = row.get("parts") or (row,)
        return any(
            self.view.resolve(*place_of_row(part)) is self.root for part in parts
        )

    def apart(
        self, files: Iterable[Path], every: Iterable[Path], known: CurrentEntries
    ) -> tuple[list[Row], list[Path]]:
        """The rows of a list that are in it, and those of ``files`` that are in none of
        them, both in the order of ``files``; see :func:`listed`. Blocking."""
        files = list(files)
        names = {row["filename"] for row in known.rows() if self.has(row)}
        mine = [file for file in files if file.name in names]
        # One that was merged into a session elsewhere is found under that one.
        rows = [
            row
            for row in listed(mine, every, alone=known.alone)
            if any(part.name in names for part in row.parts)
        ]
        taken = {file for row in rows for file in (*row.parts, *row.joined)}
        return rows, [file for file in files if file not in taken]


def project_here(view: ProjectView) -> ProjectHere | None:
    """The project of ``view`` that the working folder is in, if any."""
    try:
        root = view.resolve("", os.getcwd())
    except OSError:
        return None
    return ProjectHere(view, root) if root else None


def project_of_saved(folder: Path, live: Iterable[Location] = ()) -> ProjectHere | None:
    """:func:`project_here` by the user's projects, the sessions saved in ``folder`` as far
    as they were listed before, and the places of ``live``, those that run. Blocking."""
    if not folder.exists():
        return None
    try:
        view = build_view(open_session_index(folder), live=live, strict=False)
    except Exception as error:  # noqa: BLE001 - the list does without
        logger.warning("Projects not read", error=str(error), exc_info=True)
        return None
    return project_here(view)


__all__ = ["ProjectHere", "project_here", "project_of_saved"]
