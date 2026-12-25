"""Keep the live-session list in step with a hosting engine.

:func:`track` subscribes to the engine's session stores (new sessions, merge
and split children) and records each as live, and has new creatures wear the picture
they have in Studio; :func:`untrack_store` is the
user stop / end path, also taken when the last creature is removed, and
:func:`forget` the delete path. Server shutdown and
crashes never touch the list, so boot finds what was running.
"""

from functools import partial
from pathlib import Path
from typing import Any

import kohakuterrarium.session.run_state as run_state
from kohakuterrarium.session.files import same_session, session_key
from kohakuterrarium.session.readonly.metadata import read_session_meta
from kohakuterrarium.session.readonly.target import SUCCESSOR_KEY
from kohakuterrarium.studio.persistence.session_index.entry import STUDIO
from kohakuterrarium.studio.raising.record import WHOSE
from kohakuterrarium.studio.sessions import index_hooks
from kohakuterrarium.studio.sessions.live.registry import live_sessions
from kohakuterrarium.studio.sessions.live.starting import file_made, store_opened
from kohakuterrarium.studio.sessions.registry import registry_for
from kohakuterrarium.terrarium.session.observers import observe_session_stores
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

_face_of = deferred("kohakuterrarium.studio.raising.faces:face_of")
_pick_face = deferred("kohakuterrarium.studio.raising.faces:pick_face")

# In the mark of a session that Studio compares: which generation runs there.
GENERATION = "generation"
_LISTENER_ATTR = "_kt_live_listener"
# The sessions that somebody else in this process loads after a restart, by their
# keys: a file of each, and who that is.
_kept: dict[str, tuple[Path, dict[str, str]]] = {}


def _store_path(store: Any) -> str | None:
    if store is None or getattr(store, "_readonly", False):
        return None
    path = getattr(store, "path", None)
    return str(path) if path else None


def keep(path: str, by: dict[str, str]) -> None:
    """``by`` loads the session with that file itself whenever it is needed."""
    _kept[session_key(path)] = Path(path), by
    rows = live_sessions()
    for row in rows.rows():
        if same_session(row["path"], path):
            rows.remove(row["path"])


def kept_by(
    path: str | Path, started_by: Any, *, key: str | None = None
) -> dict[str, str] | None:
    """Who keeps the session with that file for itself, else ``None``.

    ``started_by`` is what the file says about its start: a session that was joined
    with one of the user belongs to the user, whoever loads it.
    ``key`` is the :func:`session_key` of the file, when the caller has it. Studio
    keeps what its mark says, whether or not it has loaded the session, and says which
    ``creature`` it is, whatever that is called now, and which ``generation`` of it runs
    in one of a comparison.
    """
    if isinstance(started_by, dict) and started_by.get("kind") == STUDIO:
        by = {"kind": STUDIO, "id": str(started_by.get("id") or "")}
        more = {key: started_by.get(key) for key in (WHOSE, GENERATION)}
        return by | {key: str(value) for key, value in more.items() if value}
    if not _kept:
        return None
    _path, by = _kept.get(key or session_key(path), (None, None))
    kind = started_by.get("kind") if isinstance(started_by, dict) else None
    return by if by and by.get("kind") == kind else None


def kept_files() -> list[tuple[Path, dict[str, str]]]:
    """A file of every session that somebody in this process keeps, and who that is."""
    return list(_kept.values())


def release(path: str) -> None:
    """The session with that file is like every other one again."""
    if path:
        _kept.pop(session_key(path), None)


def mark_live(engine: Any, graph_id: str, store: Any) -> dict | None:
    """Record ``store`` as a live session of ``engine`` (requires blocking).

    One that is kept gets no row: whoever keeps it brings it back.
    """
    path = _store_path(store)
    if path is None:
        return None
    run_state.thaw(store)
    try:
        run_state.set_lifecycle(store, live=True)
    except Exception as exc:  # noqa: BLE001 - a closed store still gets its row
        logger.warning("lifecycle live mark failed", path=path, error=str(exc))
    if session_key(path) in _kept:
        return None
    return live_sessions().add(
        path,
        session_id=graph_id,
        session_dir=_session_dir_of(engine, path),
        boot_id=run_state.BOOT_ID,
        server=run_state.SERVER_KEY,
    )


def _session_dir_of(engine: Any, path: str | Path) -> str:
    return str(getattr(engine, "_session_dir", None) or Path(path).parent)


def track(engine: Any) -> None:
    """Record every current and future session store of ``engine`` as live.

    A session whose last creature is removed is forgotten like a stopped one, and
    so is one that a merge made part of another, once that one is saved.
    """
    if engine is None:
        return
    listener = getattr(engine, _LISTENER_ATTR, None)
    if listener is None:
        hosted: set[str] = set()

        def opening(graph_id: str, path: Path) -> None:
            file_made(graph_id, path, _session_dir_of(engine, path))

        def listener(graph_id: str, store: Any) -> None:
            mark_live(engine, graph_id, store)
            if (path := _store_path(store)) is not None:
                hosted.add(path)
                store_opened(store.path)

        def emptied(graph_id: str, store: Any) -> None:
            untrack_store(store)
            sessions = registry_for(engine)
            sessions.meta.pop(graph_id, None)
            sessions.stores.pop(graph_id, None)
            index_hooks.detach(graph_id)

        def saved(graph_id: str, store: Any) -> None:
            held = {_store_path(one) for one in stores.values()}
            hosted.difference_update([path for path in hosted - held if _settled(path)])

        setattr(engine, _LISTENER_ATTR, listener)
        engine.look_kept = partial(_face_of, engine)
        engine.keep_look = partial(_pick_face, engine)
        stores = observe_session_stores(
            engine, listener, opening=opening, saved=saved, emptied=emptied
        )
    stores = observe_session_stores(engine, listener)
    for graph_id, store in list(stores.items()):
        listener(graph_id, store)


def _settled(path: str) -> bool:
    """Drop the row of a session that is part of another; False while that is pending."""
    try:
        marker = read_session_meta(path).get(SUCCESSOR_KEY)
    except Exception:  # noqa: BLE001 - its row stays, and the boot looks at it again
        return True
    if not isinstance(marker, dict) or marker.get("kind") != "merge":
        return True
    if marker.get("state") != "ready":
        return False
    live_sessions().remove(path)
    return True


def untrack_store(store: Any, *, reason: str = run_state.STOP_USER) -> None:
    """A user stopped or ended the session: drop its row and record why."""
    path = _store_path(store)
    if path is None:
        return
    live_sessions().remove(path)
    try:
        run_state.set_lifecycle(store, live=False, stop_reason=reason)
    except Exception as exc:  # noqa: BLE001
        logger.warning("lifecycle stop mark failed", path=path, error=str(exc))


def forget(path: str | Path) -> bool:
    """A session file was deleted: drop its row."""
    return live_sessions().remove(path)
