"""Which sessions the saved ones of a folder record, without opening each file."""

from pathlib import Path
from typing import Any

from kohakuterrarium.studio.persistence.kin import Relations
from kohakuterrarium.studio.persistence.session_index import (
    open_session_index,
    sidecar_path_for,
)
from kohakuterrarium.studio.persistence.session_index.reconcile import is_current
from kohakuterrarium.studio.persistence.viewer.paths import (
    FoundFile,
    scan_session_files,
)
from kohakuterrarium.utils.file.look import once
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


def relations_in(folder: Path) -> dict[Path, Relations]:
    """The relations of every session file in ``folder`` and its copies (blocking).

    A file is opened when the index does not know it as it is now. Raises when one
    cannot be read.
    """
    return once(("relations", str(folder)), lambda: _relations_in(folder))


def _relations_in(folder: Path) -> dict[Path, Relations]:
    rows = _rows(folder)
    return {
        found.path: _of(found, rows.get(found.path.name))
        for found in scan_session_files(folder)
    }


def _of(found: FoundFile, row: dict[str, Any] | None) -> Relations:
    if row and not row.get("damage") and found.stat is not None:
        if is_current((row["file_mtime"], row["file_size"]), found):
            return Relations.from_dict(row["kin"])
    return Relations.read(found.path)


def _rows(folder: Path) -> dict[str, dict[str, Any]]:
    if not sidecar_path_for(folder).exists():
        return {}
    try:
        return {row["filename"]: row for row in open_session_index(folder).rows()}
    except Exception as error:  # noqa: BLE001 - the files say the same, slower
        logger.warning("Session index not used", error=str(error), exc_info=True)
        return {}


__all__ = ["relations_in"]
