"""The search index of a session, in a file of its own beside the session.

What a search works out is kept in ``.kt-search`` in the folder of the session, while
it runs and afterwards, for every format of its file. The session file is only read.
"""

from pathlib import Path
from typing import Any

from kohakuterrarium.session.search.index import HistoryIndex
from kohakuterrarium.session.search.index_files import index_file, remove_index
from kohakuterrarium.session.search.models.embedding import BaseEmbedder
from kohakuterrarium.session.search.resources import IndexResources
from kohakuterrarium.session.search.tables.inside import VectorsInside
from kohakuterrarium.session.search.tables.stored_vectors import STATE_TABLE
from kohakuterrarium.session.vault.lenient import is_file_damage
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


def history_beside(
    path: str | Path, store: Any, embedder: BaseEmbedder | None = None
) -> HistoryIndex:
    """The index of the session at ``path``, which ``store`` has open.

    Vectors that the session file holds are used again. A damaged index is made anew.
    """
    file = index_file(path)
    file.parent.mkdir(exist_ok=True)
    try:
        return _opened(path, store, embedder)
    except Exception as error:
        if not is_file_damage(error):
            raise
        logger.warning("Search index made anew", path=str(file), error=str(error))
    remove_index(path)
    return _opened(path, store, embedder)


def _opened(
    path: str | Path, store: Any, embedder: BaseEmbedder | None
) -> HistoryIndex:
    history = HistoryIndex(str(index_file(path)), embedder, store=store, inside=path)
    try:
        # The index may be from another session that had this name.
        history.forget_others()
    except BaseException:
        history.close()
        raise
    return history


def is_indexed(path: str | Path) -> bool:
    """Whether a session has an index, beside its file or a former one in it."""
    return index_file(path).exists() or bool(_inside(path)["indexed"])


def index_stats(path: str | Path, store: Any) -> dict[str, Any]:
    """What is indexed of a session: vectors in its file count, for they are used again."""
    stats = _inside(path)
    if not index_file(path).exists():
        return {**stats, "fts_blocks": 0, "model": None}
    history = history_beside(path, store)
    try:
        found = {**history.get_stats(), "model": history.model}
    finally:
        history.close()
    if found["vec_blocks"] < stats["vec_blocks"]:
        found |= {key: stats[key] for key in ("vec_blocks", "dimensions")}
    return found


def _inside(path: str | Path) -> dict[str, Any]:
    resources = IndexResources(str(path))
    try:
        return VectorsInside(resources, Path(path), STATE_TABLE).stats()
    finally:
        resources.close()


__all__ = ["history_beside", "index_stats", "is_indexed"]
