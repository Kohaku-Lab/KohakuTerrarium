"""Where the search index of a saved session is, for who names or removes it."""

from pathlib import Path

from kohakuterrarium.session.files import lasting_path
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

FOLDER = ".kt-search"
_ENDINGS = ("", "-wal", "-shm")


def index_file(session: str | Path) -> Path:
    """The index of a session, one for all the formats its file is in."""
    session = Path(session)
    return session.parent / FOLDER / f"{lasting_path(session.name)}.search"


def index_files(session: str | Path) -> list[Path]:
    """What there is of the index of a session."""
    file = index_file(session)
    beside = (file.with_name(file.name + ending) for ending in _ENDINGS)
    return [path for path in beside if path.exists()]


def remove_index(session: str | Path) -> None:
    """Delete the index of a session; one that is in use stays."""
    for path in index_files(session):
        try:
            path.unlink(missing_ok=True)
        except OSError as error:
            logger.warning("Search index not removed", path=str(path), error=str(error))


__all__ = ["FOLDER", "index_file", "index_files", "remove_index"]
