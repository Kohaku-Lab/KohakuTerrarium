"""Write the rows of another machine into the file of a session as a branch."""

from collections.abc import Callable, Mapping
from pathlib import Path
from typing import NamedTuple

from kohakuterrarium.session.conversation.continuation import (
    load_persisted_branch_view,
    persist_branch_view,
)
from kohakuterrarium.session.history.branch_paths import index_parent_paths
from kohakuterrarium.session.history.replay import resolve_selected_branches
from kohakuterrarium.session.machines.parts import AHEAD_KEY, PART_KEY
from kohakuterrarium.session.run_sync.bring import bring_runs
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.terrarium.session.event_ids import EventIdMap, remap_references
from kohakuterrarium.terrarium.session.parting.turns import (
    AwayBranch,
    AwayRows,
    find_away_rows,
    make_branch,
)
from kohakuterrarium.terrarium.session.record_copy import ArtifactCopy


class Away(NamedTuple):
    """What a part has for the session it belongs to.

    ``ahead`` is by how many seconds the clock of its machine was ahead of the host's.
    """

    part: str
    machine: str
    folder: str
    creatures: list[AwayRows]
    ahead: float = 0.0


def read_away(store: SessionStore, path: str | Path) -> Away:
    """Compare the part at ``path`` with the session in ``store`` (blocking).

    A creature that has the branch of this part already is left out.
    """
    source = SessionStore.open_readonly(path)
    try:
        meta = source.load_meta()
        part = str(meta.get("session_id") or "")
        found = []
        for name in source.event_ends():
            ours = store.get_events(name)
            if any(row.get("part") == part for row in ours):
                continue
            if rows := find_away_rows(name, ours, source.get_events(name)):
                found.append(rows)
        ArtifactCopy(source, store, same=True).finish()
        of = meta.get(PART_KEY) or {}
        return Away(
            part,
            str(of.get("machine") or ""),
            str(meta.get("pwd") or ""),
            found,
            float(of.get(AHEAD_KEY) or 0.0),
        )
    finally:
        source.close(update_status=False)


def add_branch(
    store: SessionStore,
    away: Away,
    rows: AwayRows,
    shown: Mapping[int, int],
    *,
    highest: Callable[[int], int] | None = None,
) -> AwayBranch:
    """Append the away rows of one creature, all at once, with the note about them.

    ``shown`` stays the shown branch if the session went on here, else the rows
    continue it.
    """
    name = rows.name
    branch = make_branch(
        rows,
        shown,
        highest or (lambda turn: store.max_branch_id(name, turn)),
        machine=away.machine,
        part=away.part,
        folders=(away.folder, str(store.meta.get("pwd") or "")),
        ahead=away.ahead,
    )
    ids = EventIdMap()
    for event_id in rows.shared:
        ids.add(event_id, event_id)
    # A stop in between leaves the old view, which still names every turn.
    persist_branch_view(store, name, dict(shown))
    store.append_events(
        name,
        branch.rows,
        translate=lambda row: remap_references(row, ids),
        placed=lambda row, event_id: ids.add(row.get("event_id"), event_id),
    )
    if branch.parted is None:
        persist_branch_view(store, name, branch.path)
    return branch


def bring_into_file(store: SessionStore, path: str | Path) -> bool:
    """Bring the part at ``path`` into a session that does not run (blocking).

    Returns whether anything was added.
    """
    away = read_away(store, path)
    for rows in away.creatures:
        events = store.get_events(rows.name)
        shown = resolve_selected_branches(
            events,
            index_parent_paths(events),
            load_persisted_branch_view(store, rows.name),
        )
        shown = {turn: branch for turn, branch in shown.items() if turn > 0}
        add_branch(store, away, rows, shown)
    return bring_runs(store, path) or bool(away.creatures)


__all__ = ["Away", "add_branch", "bring_into_file", "read_away"]
