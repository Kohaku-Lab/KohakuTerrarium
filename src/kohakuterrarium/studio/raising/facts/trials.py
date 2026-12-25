"""The conversations of a creature with Studio: what was tried, and what it cost."""

from pathlib import Path
from typing import Any

from kohakuterrarium.session.readonly.metadata import read_session_meta
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.studio.persistence.session_index import SessionIndex
from kohakuterrarium.studio.persistence.session_index.current import current_index
from kohakuterrarium.studio.persistence.viewer.exchanges import (
    build_exchanges_payload,
    with_times,
)
from kohakuterrarium.studio.raising.record import Records
from kohakuterrarium.studio.raising.sessions import KEEPER
from kohakuterrarium.studio.raising.team.generations import generations_of
from kohakuterrarium.studio.sessions.live.tracking import GENERATION
from kohakuterrarium.studio.usage.recorded import recorded_in
from kohakuterrarium.studio.usage.spent import Sum
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


def trials_of(
    session_dir: Path, creature: Path, count: int, said: int
) -> dict[str, Any]:
    """Every trial and comparison of ``creature``, the newest first (requires blocking).

    ``trials`` has the first ``count`` of them with the last ``said`` exchanges of each,
    ``total`` says how many there are. ``used`` adds up tokens and cost of all, by
    ``trial``, ``compared`` and ``keeper``. ``unread`` counts those that cannot be read.
    """
    records, index = Records.at(session_dir), current_index(session_dir)
    rows = [
        row
        for row in index.matching(every_file=True)
        if (row.get("studio") or {}).get("folder")
        and records.is_of(row["studio"], creature)
    ]
    rows.sort(key=lambda row: row.get("last_active") or "", reverse=True)
    now = {Path(path).name for path in records.sessions()}
    told, used, unread, marks = [], {}, 0, set()
    for row in rows:
        path, part = index.path_of(row["filename"]), row["studio"]["part"]
        try:
            use = _sum(path, index, marks)
            shown = part != KEEPER and len(told) < count
            more = _said(path, row, said) if shown else {}
        except Exception as exc:  # noqa: BLE001 - the others are still told
            logger.warning("A trial is unreadable", path=str(path), error=str(exc))
            unread += 1
            continue
        used.setdefault(part, Sum()).join(use)
        if shown:
            told.append(
                {
                    "session": row["name"],
                    "part": part,
                    "began": row.get("created_at") or "",
                    "last": row.get("last_active") or "",
                    "now": row["filename"] in now,
                    "turns": row.get("turn_count") or 0,
                    "generation": _generation(path, creature),
                    **more,
                    **_shown(use),
                }
            )
    return {
        "trials": told,
        "total": sum(row["studio"]["part"] != KEEPER for row in rows),
        "used": {part: _shown(one) for part, one in used.items()},
        "unread": unread,
    }


def _sum(path: Path, index: SessionIndex, marks: set[Any]) -> Sum:
    """What one session used that no newer one has a copy of."""
    out, rows = Sum(), recorded_in(path, index).rows
    for used in rows:
        if used.mark not in marks:
            out.add(used)
    marks.update(used.mark for used in rows)
    return out


def _shown(use: Sum) -> dict[str, float]:
    return {
        "tokens_in": use.tokens_in,
        "tokens_out": use.tokens_out,
        "cached": use.cached,
        **use.cost,
    }


def _said(path: Path, row: dict[str, Any], count: int) -> dict[str, Any]:
    store = SessionStore.open_readonly(path, snapshot=True)
    try:
        found = build_exchanges_payload(store, row["name"], limit=count)
        exchanges = with_times(store, found["agent"], found["exchanges"])
    finally:
        store.close(update_status=False)
    return {"exchanges": exchanges}


def _generation(path: Path, creature: Path) -> dict[str, Any] | None:
    """The generation that ran in a session of a comparison."""
    mark = read_session_meta(path, keys=("started_by",)).get("started_by") or {}
    key = mark.get(GENERATION)
    return generations_of(creature).told(key) if key else None


__all__ = ["trials_of"]
