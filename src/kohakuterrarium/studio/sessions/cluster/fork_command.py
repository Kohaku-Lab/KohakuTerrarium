"""``/fork`` of a creature whose team or session is on other machines."""

import asyncio
from collections.abc import Sequence
from functools import partial
from pathlib import Path
from typing import Any

from kohakuterrarium.session.readonly.metadata import read_session_meta
from kohakuterrarium.session.store.owners import OWNERS_KEY, owners_of
from kohakuterrarium.studio.persistence.live import ask_live, files_node
from kohakuterrarium.studio.persistence.teams.teams import Part, had_team, parts_of
from kohakuterrarium.studio.persistence.viewer.paths import (
    listing_folder,
    normalize_session_stem,
    resolve_session_path,
)
from kohakuterrarium.studio.sessions.cluster.fork_team import fork_team
from kohakuterrarium.terrarium.multi_node.record import teams_saved
from kohakuterrarium.terrarium.multi_node.routing import creature_graph_id
from kohakuterrarium.terrarium.service.limited import typing_as


async def fork_whole_team(
    service: Any,
    session_dir: Path,
    machine: str,
    *,
    creature_id: str,
    event_id: int | None,
    name: str | None,
) -> dict[str, Any] | None:
    """Fork the team of a creature that runs on ``machine``, on this computer.

    The place is an event of the creature's own session, else it is the team as it is
    now. None when the file that ``machine`` writes in ``session_dir`` is all of it: that
    one it forks itself. Raises ``PermissionError`` when the creature runs elsewhere.
    """
    graph_id = await _graph_of(service, machine, creature_id)
    await teams_saved(service)
    names, is_own = None, machine == files_node(service)
    if is_own:
        live = await ask_live(service, "sessions.team", graph_id)
        path, names = Path(live["path"]), live["team"]
    else:
        path = service.mirror.path_of(graph_id)
    find = partial(_file_of, session_dir, path)
    parts = await asyncio.to_thread(parts_of, path, find, names)
    if is_own and await asyncio.to_thread(_is_all, parts, event_id):
        return None
    with typing_as(await service.group.spawns.account_rights()):
        forked = await fork_team(
            service,
            [part for part in parts if part.path is not None],
            normalize_session_stem(path),
            at_event_id=event_id,
            as_now=event_id is None,
            name=name,
            find=find,
        )
    return {
        "path": forked["path"],
        "fork_point": forked["fork_point"],
        "missing": [*forked["missing"], *forked["machines_missing"]],
    }


async def _graph_of(service: Any, machine: str, creature_id: str) -> str:
    graph_id = await creature_graph_id(service, creature_id)
    if graph_id is not None and service.home_of(creature_id) == machine:
        return graph_id
    raise PermissionError(f"{machine!r} does not run {creature_id!r}")


def _is_all(parts: Sequence[Part], event_id: int | None) -> bool:
    """Whether the first part is the whole team at the place of the fork."""
    if len(parts) > 1:
        return False
    return event_id is None or not had_team(parts[0].path)


def _file_of(session_dir: Path, path: Path, name: str) -> Path | None:
    """The file of session ``name``: in the folder of the account, or beside ``path``
    when it has the same owners."""
    if (found := resolve_session_path(name, session_dir, partial=False)) is not None:
        return found
    beside = listing_folder(path)
    if beside == session_dir:
        return None
    found = resolve_session_path(name, beside, partial=False)
    return found if found is not None and _owners(found) == _owners(path) else None


def _owners(path: Path) -> list[str]:
    return owners_of(read_session_meta(path, keys=(OWNERS_KEY,)))


__all__ = ["fork_whole_team"]
