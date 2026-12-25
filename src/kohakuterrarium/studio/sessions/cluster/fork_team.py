"""Copy a saved session up to one place, with every part its team has on other machines."""

import asyncio
import shutil
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from kohakuterrarium.errors import InvalidRequestError
from kohakuterrarium.session.building import discard
from kohakuterrarium.session.machines.holder import TEAM_KEY
from kohakuterrarium.session.readonly.metadata import read_session_meta
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.lifecycle.open import open_owned_store
from kohakuterrarium.session.store.records.artifacts import artifacts_folder
from kohakuterrarium.studio.persistence.copies import copied_turn_end, until_copied
from kohakuterrarium.studio.persistence.fork import (
    fork_session_handler,
    is_nobody_yet,
    last_before,
    moment_of,
)
from kohakuterrarium.studio.persistence.live import (
    SessionNotLiveError,
    ask_live,
    written_elsewhere,
)
from kohakuterrarium.studio.persistence.team_history import places_of
from kohakuterrarium.studio.persistence.teams import Part
from kohakuterrarium.studio.sessions.cluster.members import saved_id, saved_member
from kohakuterrarium.terrarium.graph.copied_team import copied_team
from kohakuterrarium.terrarium.graph.manifest import MANIFEST_KEY
from kohakuterrarium.terrarium.service.node.registry import NodeOperationError

Forked = dict[str, Any]


async def fork_session(
    service: Any,
    session: str,
    path: Path,
    *,
    at_event_id: int | None = None,
    at_turn: int | None = None,
    name: str | None = None,
    **how: Any,
) -> Forked:
    """Fork one session with everything written so far, wherever it runs."""
    at = {"at_event_id": at_event_id, "at_turn": at_turn, **how}
    try:
        return await ask_live(service, "sessions.fork", session, fork_name=name, **at)
    except SessionNotLiveError:
        pass
    there = await asyncio.to_thread(written_elsewhere, service, path)
    if there and at_event_id is None and at_turn is not None:
        at["at_event_id"] = await copied_turn_end(
            service,
            there,
            path,
            turn=at_turn,
            agent=how.get("agent"),
            branch=how.get("branch"),
        )
    return await fork_session_handler(path, name=name, **at)


async def fork_team(
    service: Any,
    parts: Sequence[Part],
    asked: str,
    *,
    at_event_id: int | None = None,
    agent: str | None = None,
    name: str | None = None,
    **at: Any,
) -> Forked:
    """Fork every part of a team at the same moment; the answer is about ``asked``.

    The place is one of ``asked``, or of the part that has ``agent``. The copies are a
    team with each other, on the machines of the first. A part whose creatures all came
    after that moment is not copied.
    """
    by_name = {part.name: part for part in parts}
    begins, own = by_name[asked], agent
    if at_event_id is None and agent is not None:
        begins, own = await asyncio.to_thread(_part_with, agent, parts, asked)
    made: dict[str, Forked] = {}
    try:
        made[begins.name] = first = await fork_session(
            service,
            begins.name,
            begins.path,
            at_event_id=at_event_id,
            agent=own,
            name=name if begins.name == asked else None,
            **at,
        )
        moment = await _moment(begins.path, first["fork_point"])
        for part in parts:
            if part.name in made:
                continue
            last = await _last_before(service, part, moment)
            if last is None:
                continue
            made[part.name] = await fork_session(
                service,
                part.name,
                part.path,
                at_event_id=last,
                name=name if part.name == asked else None,
                may_be_empty=True,
            )
        await asyncio.to_thread(_make_team, parts, made)
    except BaseException:
        await asyncio.to_thread(_remove, made)
        raise
    return made.get(asked, first)


def _part_with(agent: str, parts: Sequence[Part], asked: str) -> tuple[Part, str]:
    """The part that has a creature, and its name there; reads the files."""
    lead_first = sorted(parts, key=lambda part: part.name != asked)
    for part, name in places_of(agent, lead_first):
        store = SessionStore.open_to_read(part.path)
        try:
            if store.get_events(name):
                return part, name
        finally:
            store.close(update_status=False)
    raise InvalidRequestError(f"No creature {agent!r} in this session")


async def _moment(path: Path, event_id: int) -> float:
    store = await open_owned_store(SessionStore.open_to_read, path)
    try:
        return await store.run(moment_of, store, event_id)
    finally:
        await asyncio.to_thread(store.close, update_status=False)


async def _last_before(service: Any, part: Part, moment: float) -> int | None:
    """The id of the last event a part had at ``moment``, 0 for none; None when none of
    its creatures was there."""
    try:
        await ask_live(service, "sessions.last_event", part.name)
    except SessionNotLiveError:
        there = await asyncio.to_thread(written_elsewhere, service, part.path)
        if there and there.connected:
            try:
                last = await there.ask(service, "sessions.last_event")
            except NodeOperationError:
                last = 0
            if last:
                await until_copied(there, part.path, last)
    # The times in a copy are by the clock of this computer.
    store = await open_owned_store(SessionStore.open_to_read, part.path)
    try:
        last = await store.run(last_before, store, moment)
        return None if await store.run(is_nobody_yet, store, last) else last
    finally:
        await asyncio.to_thread(store.close, update_status=False)


def _make_team(parts: Sequence[Part], made: Mapping[str, Forked]) -> None:
    """Have the forks name each other; their creatures get ids of their own."""
    files = {name: Path(one["path"]) for name, one in made.items()}
    members = [
        saved_member(saved_id(files[part.name]), part.node, files[part.name])
        for part in parts
        if part.name in files
    ]
    firsts = {part.name: _record(part.path) for part in parts}
    records = {name: (_record(file), firsts.pop(name)) for name, file in files.items()}
    # A session from before graphs were recorded has none.
    whole = {name: both for name, both in records.items() if all(both)}
    graphs = copied_team(whole, left_out=[one for one in firsts.values() if one])
    for name, file in files.items():
        store = SessionStore(str(file))
        try:
            if len(members) > 1:
                store.meta[TEAM_KEY] = members
            if name in graphs:
                store.meta[MANIFEST_KEY] = graphs[name]
        finally:
            store.close(update_status=False)


def _record(path: Path) -> Any:
    return read_session_meta(path, keys=(MANIFEST_KEY,)).get(MANIFEST_KEY)


def _remove(made: Mapping[str, Forked]) -> None:
    for one in made.values():
        path = Path(one["path"])
        discard(path)
        shutil.rmtree(artifacts_folder(path), ignore_errors=True)


__all__ = ["fork_session", "fork_team"]
