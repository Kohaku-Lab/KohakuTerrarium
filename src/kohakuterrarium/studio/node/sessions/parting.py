"""Take in what another machine recorded of a session that runs on this node."""

import asyncio
import shutil
from dataclasses import replace
from pathlib import Path
from typing import Any

from kohakuterrarium.core.conversation.file_note import FILE_NOTE, file_note_text
from kohakuterrarium.errors import ConflictError
from kohakuterrarium.session.conversation.continuation import (
    live_branch_path,
    persist_branch_view,
)
from kohakuterrarium.session.run_sync.bring import bring_runs
from kohakuterrarium.studio.node.sessions.open_store import require_open_store
from kohakuterrarium.studio.persistence.workspace_move import is_idle
from kohakuterrarium.terrarium.creature.naming import record_key
from kohakuterrarium.terrarium.service.node.registry import node_op
from kohakuterrarium.terrarium.session.parting.bring import (
    Away,
    add_branch,
    read_away,
)
from kohakuterrarium.terrarium.session.parting.turns import AwayRows
from kohakuterrarium.utils.config_dir import config_dir
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


@node_op("sessions.bring_in")
async def bring_in(
    service: Any, *, session_id: str, path: str, staged: bool = False
) -> None:
    """Add the part of a session in the file ``path``, each creature's as a branch.

    ``path`` is absolute or below the config folder of this node. What the session
    shows stays, or goes on with the part when nothing was said here since. The folder
    of a ``staged`` file is deleted.
    """
    file = config_dir() / path
    try:
        await _bring_in(service.engine, session_id, file)
    finally:
        if staged:
            await asyncio.to_thread(shutil.rmtree, file.parent, True)


async def _bring_in(engine: Any, session_id: str, file: Path) -> None:
    graph_id, store = require_open_store(engine, session_id)
    away = await asyncio.to_thread(read_away, store, file)
    agents = {
        record_key(creature): creature.agent
        for creature in engine.list_creatures()
        if creature.graph_id == graph_id
    }
    for rows in away.creatures:
        agent = agents.get(rows.name)
        if agent is None:
            await store.run(add_branch, store, away, rows, {})
        else:
            await _add_live(agent, store, away, rows)
    await store.run(bring_runs, store, file)
    # Whoever has the part deletes it next, so it has to be in the file.
    await store.run(store.flush)


async def _add_live(agent: Any, store: Any, away: Away, rows: AwayRows) -> None:
    """Add a branch to a running creature, between two of its steps."""
    name = rows.name
    if not is_idle(agent):
        # A turn that begins has no rows yet.
        rows = replace(rows, went_on_here=True)

    def highest(turn: int) -> int:
        own = agent._branch_id if agent._turn_index == turn else 0
        return max(own, store.max_branch_id(name, turn))

    made = add_branch(store, away, rows, live_branch_path(agent), highest=highest)
    if made.parted is None:
        turn = max(made.path)
        try:
            await agent.select_branch(turn, made.path[turn])
        except ConflictError:
            # A turn began meanwhile, so the creature went on here after all.
            persist_branch_view(store, name, live_branch_path(agent))
    note = next(row for row in reversed(made.rows) if row["type"] == FILE_NOTE)
    router = getattr(agent, "output_router", None)
    if router is not None:
        told = {"note": note, "recorded": True}
        router.notify_activity(FILE_NOTE, file_note_text(note), metadata=told)


__all__ = ["bring_in"]
