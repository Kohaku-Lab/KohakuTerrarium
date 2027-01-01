"""The teams on several machines among the sessions that come back after a start.

Each is hidden until its members on other machines are known, which is looked up as
soon as its own sessions are back, whatever else still comes.
"""

import asyncio
from collections.abc import AsyncIterator, Callable, Collection
from contextlib import ExitStack, asynccontextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from kohakuterrarium.api.routes.persistence.resume.absent import bring_back
from kohakuterrarium.session.machines.holder import TEAM_KEY
from kohakuterrarium.session.readonly.metadata import read_session_meta
from kohakuterrarium.studio.persistence.viewer.paths import (
    listing_folder,
    normalize_session_stem,
)
from kohakuterrarium.studio.sessions.live import live_sessions, path_key
from kohakuterrarium.terrarium.multi_node.record import record_of
from kohakuterrarium.utils.async_utils import end_tasks
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# From the session folder of a row, the service that has it, or None (blocking).
Resolve = Callable[[str], Any]


@dataclass
class _Parts:
    """The sessions that come back, by file; those of one team know each other."""

    graphs: dict[str, str] = field(default_factory=dict)
    beside: dict[str, set[str]] = field(default_factory=dict)
    rows: list[dict] = field(default_factory=list)

    @classmethod
    def among(cls, rows: Collection[dict]) -> "_Parts":
        """The parts of teams among ``rows`` (blocking)."""
        found, teams = cls(), {}
        for row in rows:
            try:
                team = read_session_meta(row["path"]).get(TEAM_KEY) or ()
            except (OSError, ValueError):
                continue  # Whoever restores it says why.
            if len(team) > 1:
                key = path_key(row["path"])
                teams[key] = {one.get("file") or one["sid"] for one in team}
                found.graphs[key] = str(row.get("session_id") or "")
                found.rows.append(row)
        names = {key: normalize_session_stem(Path(key)) for key in teams}
        found.beside = {
            key: {
                other
                for other, name in names.items()
                if name in team or found.graphs[other] in team
            }
            for key, team in teams.items()
        }
        return found


@asynccontextmanager
async def shown_whole(
    resolve: Resolve, rows: list[dict] | None = None
) -> AsyncIterator[Callable[[dict], None]]:
    """While sessions come back, list none that is a part of a team before that is known.

    ``rows`` are those that come back, without them all. Yields what is to be called
    with the outcome of each; the block ends once all teams are known.
    """
    with ExitStack() as held:
        parts = _Parts()
        try:
            found = live_sessions().rows if rows is None else lambda: rows
            parts = await asyncio.to_thread(lambda: _Parts.among(found()))
            for row in parts.rows:
                service = await asyncio.to_thread(resolve, row.get("session_dir") or "")
                if service is not None:
                    graphs = {str(row.get("session_id") or "")}
                    held.enter_context(record_of(service).assembles(graphs))
        except Exception:  # noqa: BLE001 - only the list shows more rows then
            logger.exception("the teams that come back are not known")
        came: asyncio.Queue[dict | None] = asyncio.Queue()
        rejoining = asyncio.create_task(_rejoin(resolve, parts, came))
        try:
            yield came.put_nowait
            came.put_nowait(None)
            await rejoining
        finally:
            await end_tasks(rejoining)


async def _rejoin(
    resolve: Resolve, parts: _Parts, came: "asyncio.Queue[dict | None]"
) -> None:
    """Bring back the members on other machines of each session that ``came`` back, once
    the others of its team did that come back here."""
    over: set[str] = set()
    waiting: dict[str, dict] = {}
    while (outcome := await came.get()) is not None:
        key = path_key(outcome["path"])
        over.add(key)
        if outcome.get("status") == "restored":
            waiting[key] = outcome
        for one in [k for k in waiting if parts.beside.get(k, set()) <= over]:
            await _rejoin_one(resolve, parts, waiting.pop(one))
    for outcome in waiting.values():
        await _rejoin_one(resolve, parts, outcome)


async def _rejoin_one(resolve: Resolve, parts: _Parts, outcome: dict) -> None:
    path, key = Path(outcome["path"]), path_key(outcome["path"])
    row = live_sessions().get(path) or {}
    session_dir = row.get("session_dir") or str(listing_folder(path))
    try:
        service = await asyncio.to_thread(resolve, session_dir)
        if service is None:
            return
        await bring_back(service, path)
    except Exception:  # noqa: BLE001 - the other teams come back all the same
        logger.exception("a team did not come back", path=str(path))
        return
    for one in {key, *parts.beside.get(key, ())}:
        record_of(service).assembling.discard(parts.graphs.get(one, ""))


__all__ = ["shown_whole"]
