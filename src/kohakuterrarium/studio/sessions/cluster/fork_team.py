"""Copy a saved session up to one place, with every part its team has on other machines."""

import asyncio
import platform
import shutil
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Any

from kohakuterrarium.errors import InvalidRequestError
from kohakuterrarium.session.building import discard
from kohakuterrarium.session.machines.holder import HOST_NODE, TEAM_KEY
from kohakuterrarium.core.conversation.file_note import NOT_IN_BRANCH
from kohakuterrarium.session.readonly.metadata import read_session_meta
from kohakuterrarium.session.repair.note import add_file_note
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.lifecycle.open import open_owned_store
from kohakuterrarium.llm.media.stored import artifacts_folder
from kohakuterrarium.session.store.team.then import team_then
from kohakuterrarium.studio.persistence.copies import copied_turn_end, until_copied
from kohakuterrarium.studio.persistence.fork import (
    fork_session_handler,
    is_nobody_there,
    last_before,
    moment_of,
)
from kohakuterrarium.studio.persistence.live import (
    SessionNotLiveError,
    ask_live,
    written_elsewhere,
)
from kohakuterrarium.studio.persistence.teams.history import places_of
from kohakuterrarium.studio.persistence.teams.teams import Part, parts_then
from kohakuterrarium.studio.sessions.cluster.members import saved_id, saved_member
from kohakuterrarium.terrarium.graph.copied_team import copied_team
from kohakuterrarium.terrarium.graph.manifest import MANIFEST_KEY
from kohakuterrarium.terrarium.service.node.registry import NodeOperationError
from kohakuterrarium.terrarium.session.own_order import (
    ORDER_KEY,
    order_in,
    order_of_copy,
)

Forked = dict[str, Any]

# Later than every clock; infinity does not cross to another process.
_NOW = 1e12
# Enough of an event to know that there is one.
_ANY = frozenset({"type"})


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
    find: Callable[[str], Path | None],
    as_now: bool = False,
    **at: Any,
) -> Forked:
    """Fork every part that a team had at one moment; the answer is about ``asked``.

    ``parts`` are those of today. The place is one of ``asked``, or of the part that has
    ``agent``; with ``as_now`` it is the end of all. The copies are a team with each
    other, on the machines of the first. A part that had no creature at that moment is
    not copied. ``find`` gives the file of a session that is no part any more.
    """
    by_name = {part.name: part for part in parts}
    begins, own = by_name[asked], agent
    if as_now:
        at_event_id, own = await _last_before(service, begins, _NOW) or 0, None
        at |= {"moment": _NOW, "may_be_empty": True}
    elif at_event_id is None and agent is not None:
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
        moment = _NOW
        if not as_now:
            moment = await _moment(begins.path, first["fork_point"])
        others, gone = await asyncio.to_thread(parts_then, begins, parts, moment, find)
        here = await asyncio.to_thread(_creatures_of, first)
        for part in others:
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
                moment=moment,
            )
            theirs = await asyncio.to_thread(_creatures_of, made[part.name])
            if here & theirs:
                # It was one with a part that is copied already, and is in that copy.
                await asyncio.to_thread(_remove, {"": made.pop(part.name)})
            here |= theirs
        copied = [part for part in (begins, *others) if part.name in made]
        # The event of the cut is one of this part only; the others go by the clock.
        ends = {begins.name: first["fork_point"]}
        await asyncio.to_thread(_make_team, parts, copied, made, moment, ends)
        away = sorted({_machine(part.node) for part in gone})
        if away:
            await asyncio.to_thread(_say_gone, first, away)
    except BaseException:
        await asyncio.to_thread(_remove, made)
        raise
    missing = [name for one in made.values() for name in one["missing"]]
    return {**made.get(asked, first), "missing": missing, "machines_missing": away}


def _machine(node: str) -> str:
    return platform.node() if node == HOST_NODE else node


def _creatures_of(forked: Forked) -> set[str]:
    """Every id that the creatures of a fork have or had in the first session."""
    creatures = (_record(Path(forked["path"])) or {}).get("creatures") or ()
    return {
        one_id
        for one in creatures
        for one_id in (one["creature_id"], *(one.get("former_ids") or ()))
    }


def _say_gone(forked: Forked, machines: list[str]) -> None:
    """Write into a fork of which machines the files are gone."""
    store = SessionStore(forked["path"])
    try:
        add_file_note(store, NOT_IN_BRANCH, machines=machines)
    finally:
        store.close(update_status=False)


def _part_with(agent: str, parts: Sequence[Part], asked: str) -> tuple[Part, str]:
    """The part that has a creature, and its name there; reads the files."""
    lead_first = sorted(parts, key=lambda part: part.name != asked)
    for part, name in places_of(agent, lead_first):
        store = SessionStore.open_to_read(part.path)
        try:
            if store.get_event_fields(name, _ANY):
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
        return None if await store.run(is_nobody_there, store, last, moment) else last
    finally:
        await asyncio.to_thread(store.close, update_status=False)


def _make_team(
    today: Sequence[Part],
    parts: Sequence[Part],
    made: Mapping[str, Forked],
    moment: float,
    ends: Mapping[str, int],
) -> None:
    """Have the forks of ``parts`` name each other; their creatures get ids of their own.

    ``ends`` has the event that ends a part, where one does.
    """
    files = {name: Path(one["path"]) for name, one in made.items()}
    members = [
        saved_member(saved_id(files[part.name]), part.node, files[part.name])
        for part in parts
    ]
    records = {}
    for part in parts:
        copy = _record(files[part.name])
        end = ends.get(part.name)
        records[part.name] = copy, copy and _record_then(part.path, moment, copy, end)
    # A session from before graphs were recorded has none.
    whole = {name: both for name, both in records.items() if all(both)}
    now = [_record(part.path) for part in today]
    graphs = copied_team(whole, left_out=[one for one in now if one])
    ids = _new_ids({name: whole[name][0] for name in graphs}, graphs)
    for name, file in files.items():
        store = SessionStore(str(file))
        try:
            if len(members) > 1:
                store.meta[TEAM_KEY] = members
            if name in graphs:
                store.meta[MANIFEST_KEY] = graphs[name]
                if any((order := order_in(store.meta)).values()):
                    store.meta[ORDER_KEY] = order_of_copy(order, ids)
        finally:
            store.close(update_status=False)


def _new_ids(copies: Mapping[str, Any], graphs: Mapping[str, Any]) -> dict[str, str]:
    """By every id that a creature of ``copies`` has or had, the one it has in ``graphs``."""
    return {
        one_id: now["creature_id"]
        for name, copy in copies.items()
        for before, now in zip(copy["creatures"], graphs[name]["creatures"])
        for one_id in (*(before.get("former_ids") or ()), before["creature_id"])
    }


def _record(path: Path) -> Any:
    return read_session_meta(path, keys=(MANIFEST_KEY,)).get(MANIFEST_KEY)


def _record_then(
    path: Path, moment: float, copy: Mapping[str, Any], at_event_id: int | None
) -> Any:
    """The record that the session at ``path`` had when ``copy`` was cut."""
    store = SessionStore.open_to_read(path)
    try:
        who = copy["creatures"][0]["name"]
        return team_then(store, moment, who, at_event_id).graph
    finally:
        store.close(update_status=False)


def _remove(made: Mapping[str, Forked]) -> None:
    for one in made.values():
        path = Path(one["path"])
        discard(path)
        shutil.rmtree(artifacts_folder(path), ignore_errors=True)


__all__ = ["fork_session", "fork_team"]
