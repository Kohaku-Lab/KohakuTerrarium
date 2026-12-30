"""A new copy for a bud whose session comes back after its copy was deleted (blocking)."""

import os
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from kohakuterrarium.core.config.foreign.parts import folder_part
from kohakuterrarium.errors import InvalidRequestError
from kohakuterrarium.session.own.parts import Known
from kohakuterrarium.session.own.resuming import known_of
from kohakuterrarium.terrarium.budding.copies import PLACE, births_in, is_inside
from kohakuterrarium.terrarium.budding.folder import OwnFolder, make_own, tidy, why_not
from kohakuterrarium.terrarium.graph.manifest import MANIFEST_KEY
from kohakuterrarium.utils.config_dir import config_dir
from kohakuterrarium.utils.file.path import real_path
from kohakuterrarium.utils.limits import current_limits
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


class GoneCopies:
    """The copies that creatures of the session at ``path`` worked in and that are gone.

    Only a folder and a project that the session is ``known`` to use here count.
    """

    def __init__(self, path: Path, known: Known) -> None:
        self._path, self._known = path, known
        self._births: list[OwnFolder] | None = None
        self._made: dict[str, OwnFolder | None] = {}

    def of(self, folder: Any) -> tuple[OwnFolder, str] | None:
        """The gone copy that ``folder`` was in, and the folder of the project to make a
        new one of; None when ``folder`` is there, or there can be none."""
        if not _was_copy(folder) or os.path.isdir(folder) or current_limits():
            return None
        if self._births is None:
            self._births = births_in(self._path)
        if (own := self._copy_at(folder)) is None:
            return None
        project = self._project_of(own)
        for one in (folder, own.stands_for):
            if not self._known.has(folder_part(one)):
                return None
        return None if why_not(project) else (own, project)

    def _copy_at(self, folder: str) -> OwnFolder | None:
        folder = real_path(folder)
        found = (own for own in self._births or () if is_inside(folder, own.root))
        return next(found, None)

    def _project_of(self, own: OwnFolder) -> str:
        """The folder it was a copy of; when that is a copy that is gone too, its origin."""
        folder = own.stands_for
        for _ in self._births or ():
            if os.path.isdir(folder) or (above := self._copy_at(folder)) is None:
                break
            inside = os.path.relpath(real_path(folder), above.root)
            folder = os.path.normpath(os.path.join(above.source, inside))
        return folder

    def make_again(self, folder: Any) -> tuple[str, OwnFolder | None] | None:
        """Where to work instead of ``folder`` in a gone copy, and the new copy.

        Creatures of one copy get one. When Git cannot make it that is the project
        itself, without a copy. None when no copy is gone.
        """
        if (gone := self.of(folder)) is None:
            return None
        old, project = gone
        root = Path(old.root)
        if old.root not in self._made:
            try:
                place = root.parent.parent
                new = make_own(project, place, root.name, str(self._path))
            except InvalidRequestError as exc:
                logger.warning("A bud gets no new copy", folder=folder, error=str(exc))
                new = None
            self._made[old.root] = new
        if (new := self._made[old.root]) is None:
            return project, None
        now = Path(new.root) / os.path.relpath(real_path(folder), old.root)
        now.mkdir(parents=True, exist_ok=True)
        return str(now), new

    def undo(self) -> None:
        """Remove the new copies of a session that did not come back after all."""
        for new in self._made.values():
            if new is not None:
                tidy(new)
        self._made.clear()


def _was_copy(folder: Any) -> bool:
    """Whether ``folder`` is where this KT has the copies of buds."""
    if not isinstance(folder, str) or PLACE not in Path(folder).parts:
        return False
    return is_inside(real_path(folder), real_path(config_dir()))


def gone_copies(path: Path, meta: Mapping[str, Any]) -> frozenset[str]:
    """The creatures of a saved session that get a new copy of their project when it
    comes back, by id."""
    manifest = meta.get(MANIFEST_KEY)
    rows = manifest.get("creatures") if isinstance(manifest, Mapping) else None
    asked = [one for one in rows or () if _was_copy(one.get("pwd"))]
    if not asked:
        return frozenset()
    gone = GoneCopies(path, known_of(path, meta))
    return frozenset(one["creature_id"] for one in asked if gone.of(one["pwd"]))


__all__ = ["GoneCopies", "gone_copies"]
