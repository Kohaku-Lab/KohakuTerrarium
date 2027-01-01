"""Members of teams that were removed on other machines and whose files do not say it in
their metadata."""

from pathlib import Path
from typing import Any

from kohakuterrarium.session.machines.holder import REMOVED_KEY
from kohakuterrarium.session.readonly.view import SessionReadView
from kohakuterrarium.session.run_state import read_lifecycle
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.joined.names import MANIFEST_KEY
from kohakuterrarium.session.store.team.steps import STEP_PREFIX, steps_of
from kohakuterrarium.studio.persistence.session_index.reconcile import (
    read_entry_from_disk,
)
from kohakuterrarium.studio.persistence.session_index.store import SessionIndex
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# So long after its last creature a session has ended.
_ENDS_WITHIN = 10.0


def mark_removed(index: SessionIndex) -> int:
    """Have each session of ``index`` that lost its last creature while it was in a team
    say so, when its record tells it; how many did (blocking).

    Looked at are those that name a team which does not name them.
    """
    rows = {row["name"]: row for row in index.rows()}
    marked = 0
    for name, row in rows.items():
        team = (row.get("team") or {}).keys() - {name}
        if (row.get("lifecycle") or {}).get("live") or all(
            name in (rows[one].get("team") or {}) for one in team if one in rows
        ):
            continue
        path = index.path_of(row["filename"])
        try:
            if (at := _emptied_at(path)) is not None:
                _mark(index, path, row, at)
                marked += 1
        except Exception as error:  # noqa: BLE001 - it stays a row of its own
            logger.info("Not known as removed", path=str(path), error=str(error))
    return marked


def _emptied_at(path: Path) -> float | None:
    """When the last creature of a session was removed, by the last change of its team;
    None when somebody was left then, or it ran again since."""
    with SessionReadView(path) as reader:
        meta = reader.load_meta(discover_agents=False)
        steps = steps_of(reader.items("state", prefix=STEP_PREFIX))
    life = read_lifecycle(meta)
    if not steps or life.get("live"):
        return None
    step: dict[str, Any] = steps[0][1]
    if abs((life.get("updated_at") or 0.0) - step["ts"]) > _ENDS_WITHIN:
        return None
    left = {name for one in step["before"] for name in one.get("left") or ()}
    # The copy of a session on another machine keeps the last graph that had somebody.
    graph = meta.get(MANIFEST_KEY) or {}
    there = {one["name"] for one in graph.get("creatures") or ()}
    return step["ts"] if left and there <= left else None


def _mark(index: SessionIndex, path: Path, row: dict[str, Any], at: float) -> None:
    store = SessionStore(path, writer_lock=True, brief=True)
    try:
        store.meta[REMOVED_KEY] = at
        store.checkpoint()
    finally:
        store.close(update_status=False)
    if (entry := read_entry_from_disk(path, row)) is not None:
        index.upsert(entry)


__all__ = ["mark_removed"]
