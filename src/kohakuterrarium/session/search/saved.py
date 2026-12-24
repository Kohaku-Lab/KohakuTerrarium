"""The search index of a saved session, in a file of its own beside the session.

Reading a session leaves its file as it is, so what a search works out is kept in
``.kt-search`` in the folder of the session. It can be deleted at any time.
"""

from pathlib import Path
from typing import Any

from kohakuterrarium.session.search.embedding import BaseEmbedder
from kohakuterrarium.session.search.index import STATE_TABLE, HistoryIndex
from kohakuterrarium.session.search.resources import IndexResources
from kohakuterrarium.session.search.saved_files import index_file, remove_index
from kohakuterrarium.session.search.tables.inside import VectorsInside
from kohakuterrarium.session.vault.lenient import is_file_damage
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


def saved_history(
    path: str | Path, store: Any, embedder: BaseEmbedder | None = None
) -> HistoryIndex:
    """The index of the saved session at ``path``, which ``store`` has open to read.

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
    file = str(index_file(path))
    history = HistoryIndex(file, embedder, store=store, inside=path)
    try:
        # The index may be from another session that had this name.
        history.forget_others(store.load_meta().get("agents", []))
    except BaseException:
        history.close()
        raise
    return history


def saved_stats(path: str | Path, store: Any) -> dict[str, Any]:
    """What is indexed of a saved session, in its file or beside it."""
    found = []
    if index_file(path).exists():
        history = saved_history(path, store)
        try:
            found.append(history.get_stats())
        finally:
            history.close()
    resources = IndexResources(str(path))
    try:
        found.append(VectorsInside(resources, Path(path), STATE_TABLE).stats())
    finally:
        resources.close()
    return max(found, key=lambda one: (one["vec_blocks"], one["fts_blocks"]))


__all__ = ["saved_history", "saved_stats"]
