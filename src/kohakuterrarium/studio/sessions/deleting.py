"""Delete the copies that other machines have of a deleted session."""

import asyncio
from collections.abc import Awaitable, Callable, Collection, Iterable, Sequence
from dataclasses import replace
from functools import partial
from pathlib import Path
from typing import TYPE_CHECKING, Any

from kohakuterrarium.session.machines.holder import HOST_NODE
from kohakuterrarium.studio.persistence.artifacts.use import (
    is_shared,
    shared_with_others,
)
from kohakuterrarium.studio.persistence.deletion import (
    Deletion,
    WorkerCopy,
    copy_deleted,
    delete_saved,
    describe_deletion,
    joined_into,
    joined_into_each,
    put_aside,
    session_ids,
    waiting_copies,
    worker_copies,
)
from kohakuterrarium.studio.persistence.recently_deleted.days import days_kept
from kohakuterrarium.studio.persistence.recently_deleted.putting import (
    deleted_in,
    frees_now,
)
from kohakuterrarium.studio.persistence.store import session_targets_of
from kohakuterrarium.studio.persistence.viewer.paths import normalize_session_stem
from kohakuterrarium.studio.sessions.registry import meta_for
from kohakuterrarium.studio.sessions.stop.remote import stop_absent
from kohakuterrarium.terrarium.multi_node.away.stopped_sessions import absent_sessions
from kohakuterrarium.terrarium.multi_node.channels.replication import forget_graphs
from kohakuterrarium.terrarium.multi_node.record import record_of
from kohakuterrarium.terrarium.multi_node.routing import graph_homes
from kohakuterrarium.terrarium.service.node.registry import NodeOperationError
from kohakuterrarium.utils.deferred import deferred, deferred_module
from kohakuterrarium.utils.file.look import one_look
from kohakuterrarium.utils.logging import get_logger

if TYPE_CHECKING:
    from kohakuterrarium.terrarium.multi_node.service import (
        MultiNodeTerrariumService,
    )

delete_desks_of = deferred("kohakuterrarium.computer.desks:delete_desks_of")
desks_of = deferred("kohakuterrarium.computer.desks:desks_of")
older_worker = deferred_module("kohakuterrarium.studio.sessions.deletion.older_worker")

logger = get_logger(__name__)

_SECONDS = 60.0
_ASK_SECONDS = 3.0

Run = Callable[..., Awaitable[Any]]


def mirror_of(service: Any, session_dir: Path) -> Any:
    """The mirror writer of ``service``, if it writes below ``session_dir``."""
    mirror = getattr(service, "mirror", None)
    if mirror is None or mirror.folder.parent.resolve() != session_dir.resolve():
        return None
    return mirror


def is_connected(service: Any, node: str) -> bool:
    """Whether the machine ``node`` can be asked now."""
    connected = getattr(service, "connected_nodes", None)
    return callable(connected) and node in connected()


async def describe(
    service: Any, name: str, session_dir: Path, *, run: Run = asyncio.to_thread
) -> dict[str, Any] | None:
    """What deleting a session concerns, on this computer and on its machines.

    ``frees`` is the room that it would give for good, when the disk runs short.
    ``node`` names the machines with a copy. With ``node_away`` it names only those
    that are away, whose copies are deleted when they are back.
    """
    found = await _describe(service, name, session_dir, run)
    if found is None:
        return None
    now, away = found.pop("now"), found.pop("away")
    del found["pearl_ids"]
    return found | {
        "node": ", ".join(away or now),
        "node_away": bool(away),
        "days": await run(days_kept),
        "frees": await run(frees_now, [name], session_dir),
    }


async def _describe(
    service: Any, name: str, session_dir: Path, run: Run
) -> dict[str, Any] | None:
    """The counts, and the machines with a copy: connected (``now``) and ``away``."""
    found = await run(describe_deletion, name, session_dir)
    if found is None:
        return None
    ids, nodes = found.pop("session_ids"), found.pop("nodes")
    away = [node for node in nodes if not is_connected(service, node)]
    found["desks"] = await count_desks(await run(_ids_of, name, session_dir))
    present = [node for node in nodes if node not in away]
    answers = await asyncio.gather(
        *(_files_there(service, node, ids) for node in present)
    )
    for node, there in zip(present, answers, strict=True):
        found["desks"] += there.pop("desks", 0)
        if node == nodes[0] and not found["files"]:
            found |= there
    return found | {"now": present, "away": away}


def _ids_of(name: str, session_dir: Path) -> set[str]:
    return session_ids(session_targets_of(name, session_dir))


async def count_desks(sessions: set[str]) -> int:
    """How many desktops of these sessions are kept; 0 when no place answers soon."""
    try:
        return len(await asyncio.wait_for(desks_of(sessions), _ASK_SECONDS))
    except asyncio.TimeoutError:
        return 0


async def _files_there(service: Any, node: str, ids: list[str]) -> dict[str, int]:
    try:
        return await service.node_call(
            "sessions.saved_files",
            {"session_ids": ids},
            node=node,
            timeout=_ASK_SECONDS,
        )
    except Exception as exc:  # noqa: BLE001 - the count is only shown
        logger.info("a machine does not tell its files", node_id=node, error=str(exc))
        return {}


async def delete_session(
    service: Any,
    name: str,
    session_dir: Path,
    *,
    artifacts: bool = False,
    shared: bool | None = None,
    run: Run = asyncio.to_thread,
) -> tuple[Deletion, list[str]]:
    """Delete a session that does not run, here and on the machines that ran it.

    With ``artifacts`` its pictures, other files and desktops go too; ``shared`` says
    that another session may show its files, when that is known.
    Returns what was deleted and the machines that still have to delete their copy.
    """
    mirror = mirror_of(service, session_dir)
    own = await run(_ids_of, name, session_dir) if artifacts else set()
    ids: tuple[str, ...] = ()
    if mirror is not None:
        targets = await run(session_targets_of, name, session_dir)
        if targets and (copies := await run(worker_copies, targets, session_dir)):
            ids = copies[0].session_ids
            mirror.drop(ids)
    try:
        done = await run(
            partial(delete_saved, name, session_dir, artifacts=artifacts, shared=shared)
        )
    except BaseException:
        if mirror is not None:
            mirror.take_again(ids)
        raise
    _forget_waiting(service, done)
    if done.files and own:
        done = replace(done, desks_left=await delete_desks_of(own))
    waiting = []
    # One after the other: two workers of one computer may share their folders.
    for copy in done.workers:
        if not await delete_copy(service, session_dir, copy):
            waiting.append(copy.node)
    return done, waiting


async def describe_team(
    service: Any, names: Sequence[str], session_dir: Path, *, run: Run
) -> dict[str, Any] | None:
    """:func:`describe` of the sessions of a team, the leading one first, as of one.

    ``joined`` has the titles of those that were joined into them and go too. When a
    machine is away, ``nodes_now`` names those whose part is deleted now.
    """
    joined = await run(joined_into, names, session_dir)
    names, titles = [*names, *joined], list(filter(None, joined.values()))
    if len(names) == 1:
        about = await describe(service, names[0], session_dir, run=run)
        return about and about | {"joined": titles}
    each = [await _describe(service, name, session_dir, run) for name in names]
    found = [one for one in each if one is not None]
    if not found:
        return None
    away = _once(node for one in found for node in one["away"])
    now = _once(
        node
        for one in found
        for node in one["now"] or ([] if one["away"] else [HOST_NODE])
    )
    named = away or [node for node in now if node != HOST_NODE]
    return {
        **{key: sum(one[key] for one in found) for key in ("files", "bytes", "desks")},
        "pearls": _pearls(found),
        "joined": titles,
        "shown_elsewhere": await run(_shared, names, session_dir),
        "node": ", ".join(named),
        "node_away": bool(away),
        "nodes_now": now if away else [],
        "days": await run(days_kept),
        "frees": await run(frees_now, names, session_dir),
    }


def _pearls(found: Iterable[dict[str, Any]]) -> int:
    """How many pearls these sessions of one row have; one in several of them is one."""
    return len({pearl for one in found for pearl in one["pearl_ids"]})


async def describe_several(
    service: Any, teams: Sequence[tuple[Sequence[str], Path]], *, run: Run
) -> dict[str, Any]:
    """What deleting several sessions concerns: the names and the folder of each team.

    ``files`` and ``bytes`` are those that no other session may show, and
    ``shown_elsewhere`` says that there are more. ``node`` is as in :func:`describe`,
    ``joined`` as in :func:`describe_team`.
    """
    joined = await run(joined_into_each, teams)
    each = await run(_describe_here, with_joined(teams, joined))
    away = _once(
        node for one in each for node in one["nodes"] if not is_connected(service, node)
    )
    asked: dict[str, list[str]] = {}
    for one in each:
        if one["files"] or one["shown_elsewhere"]:
            continue
        for node in one["nodes"]:
            if node not in away:
                asked.setdefault(node, []).extend(one["session_ids"])
    there = await asyncio.gather(
        *(_files_there(service, node, ids) for node, ids in asked.items())
    )
    going = [one for one in each if not one["shown_elsewhere"]] + there
    own = set().union(*(one["own_ids"] for one in each))
    rows: dict[int, list[dict]] = {}
    for one in each:
        rows.setdefault(one["team"], []).append(one)
    return {
        "sessions": len(rows),
        "joined": [title for one in joined for title in one.values() if title],
        "files": sum(one.get("files", 0) for one in going),
        "bytes": sum(one.get("bytes", 0) for one in going),
        "shown_elsewhere": any(one["files"] and one["shown_elsewhere"] for one in each),
        "pearls": sum(map(_pearls, rows.values())),
        "desks": await count_desks(own) + sum(one.get("desks", 0) for one in there),
        "node": ", ".join(away or _once(node for one in each for node in one["nodes"])),
        "node_away": bool(away),
        "days": await run(days_kept),
        "frees": await run(_frees, with_joined(teams, joined)),
    }


def _frees(teams: Iterable[tuple[Sequence[str], Path]]) -> int:
    return sum(frees_now(names, folder) for names, folder in teams)


def with_joined(
    teams: Iterable[tuple[Sequence[str], Path]], joined: Iterable[Iterable[str]]
) -> list[tuple[list[str], Path]]:
    """``teams``, each with the sessions that were ``joined`` into it."""
    return [
        ([*names, *more], folder)
        for (names, folder), more in zip(teams, joined, strict=True)
    ]


def _describe_here(teams: Sequence[tuple[Sequence[str], Path]]) -> list[dict]:
    """What this computer knows of each session of the teams that is there."""
    with one_look():
        shared = shared_after(teams)
        return [
            found | {"team": at, "own_ids": _ids_of(name, folder)}
            for at, (names, folder) in enumerate(teams)
            for name in names
            if (found := describe_deletion(name, folder, shared=shared[at]))
        ]


def shared_after(teams: Sequence[tuple[Sequence[str], Path]]) -> list[bool]:
    """Whether another session may show the files of a team once all these are gone."""
    with one_look():
        return shared_with_others(
            [
                [path for name in names for path in session_targets_of(name, folder)]
                for names, folder in teams
            ]
        )


def _once(nodes: Iterable[str]) -> list[str]:
    return list(dict.fromkeys(nodes))


async def delete_team(
    service: Any,
    names: Sequence[str],
    session_dir: Path,
    *,
    artifacts: bool,
    shared: bool | None = None,
    joined: Collection[str] = (),
    for_good: bool = False,
    run: Run,
) -> tuple[Deletion, list[str]]:
    """Delete the sessions of a team, the leading one first in ``names``, and those of
    them that were ``joined`` into the others.

    For the days that are set they are put aside as one, unless it is ``for_good``. Else it is
    :func:`delete_session` of each, the leading one last: so a deletion that fails
    halfway leaves the team in the list by the same name.
    """
    if not for_good and await run(days_kept):
        return await _put_aside(service, names, session_dir, joined, run), []
    if artifacts and shared is None:
        shared = await run(_shared, names, session_dir)
    done, waiting = [], []
    for name in reversed(names):
        deleted, waits = await delete_session(
            service, name, session_dir, artifacts=artifacts, shared=shared, run=run
        )
        done.append(deleted)
        waiting += waits
    told = {one.artifacts for one in done}
    return (
        Deletion(
            tuple(path for one in done for path in one.files),
            next((one for one in ("kept", "deleted") if one in told), "none"),
            tuple(copy for one in done for copy in one.workers),
            sum(one.desks_left for one in done),
        ),
        list(dict.fromkeys(waiting)),
    )


async def _put_aside(
    service: Any,
    names: Sequence[str],
    session_dir: Path,
    joined: Collection[str],
    run: Run,
) -> Deletion:
    """Put sessions aside, and have the mirror take nothing for them meanwhile."""
    mirror = mirror_of(service, session_dir)
    ids: set[str] = set()
    if mirror is not None:
        copies = await run(_copies_of, names, session_dir)
        ids = {one for copy in copies for one in copy.session_ids}
        await _stop_everywhere(service, copies)
        mirror.drop(ids, put_aside=True)
    try:
        done = await run(partial(put_aside, names, session_dir, joined=joined))
    except BaseException:
        if mirror is not None:
            mirror.take_again(ids)
        raise
    if done.aside:
        _forget_waiting(service, done)
    return done


def _copies_of(names: Sequence[str], session_dir: Path) -> list[WorkerCopy]:
    """The copies of these sessions on other machines (blocking)."""
    return [
        copy
        for name in names
        if (targets := session_targets_of(name, session_dir))
        for copy in worker_copies(targets, session_dir)
    ]


async def _stop_everywhere(service: Any, copies: Iterable[WorkerCopy]) -> None:
    """End deleted sessions that machines run, with their last records in the copies here.

    One that is away does so once it is back.
    """
    homes, metas = graph_homes(service), meta_for(service)
    for copy in copies:
        ids = [one for one in copy.session_ids if homes.get(one) == copy.node]
        if not ids:
            continue
        if is_connected(service, copy.node):
            await _stop_there(service, copy.node, ids)
        else:
            absent = absent_sessions(service, {*ids})
            stop_absent(service, absent, metas, end_conversation=True)
        for session_id in ids:
            metas.pop(session_id, None)
        forget_graphs(service, ids)


def _forget_waiting(service: Any, done: Deletion) -> None:
    """Drop what waited for the machines of sessions that are deleted."""
    gone = {normalize_session_stem(path) for path in done.files}
    for notes in record_of(service).notes:
        notes.forget(gone)
    record_of(service).returns.settle_graphs(gone)
    record_of(service).heirs.settle(gone)


def _shared(names: Sequence[str], session_dir: Path) -> bool:
    """Whether a session that is none of these may show a file of them."""
    return is_shared([p for one in names for p in session_targets_of(one, session_dir)])


async def delete_copy(service: Any, session_dir: Path, copy: WorkerCopy) -> bool:
    """Have a machine delete its copy; False when that has to wait."""
    if mirror_of(service, session_dir) is None or not is_connected(service, copy.node):
        return False
    ids = list(copy.session_ids)
    try:
        if not await _delete_there(service, copy):
            logger.warning(
                "a machine with an older KohakuTerrarium keeps its copy of a session "
                "in a folder that cannot be reached",
                node_id=copy.node,
                session_ids=ids,
            )
            return False
    except Exception as exc:  # noqa: BLE001 - rejoined.keep_deleting tries it again
        logger.warning(
            "a machine did not delete its copy of a session",
            node_id=copy.node,
            session_ids=ids,
            error=str(exc),
        )
        record_of(service).not_deleted[copy.node].set()
        return False
    await asyncio.to_thread(copy_deleted, session_dir, copy)
    metas = meta_for(service)
    for session_id in ids:
        metas.pop(session_id, None)
    forget_graphs(service, ids)
    return True


async def _delete_there(service: Any, copy: WorkerCopy) -> bool:
    """Have a connected machine delete its copy; False when it is too old to find it."""
    if service.service_for(copy.node).knows_message_ids:
        args = {"session_ids": list(copy.session_ids), "artifacts": copy.artifacts}
        try:
            await service.node_call(
                "sessions.delete_saved", args, node=copy.node, timeout=_SECONDS
            )
            return True
        except NodeOperationError:
            pass
    # A machine from before the operations does not answer a request for one.
    return await older_worker.delete_there(
        service.host, copy.node, copy.session_ids, artifacts=copy.artifacts
    )


async def delete_waiting_copies(
    service: "MultiNodeTerrariumService", node_id: str
) -> None:
    """Have a machine that joined delete the copies of sessions deleted meanwhile.

    A session that is on this computer again is left alone. One that can still come back
    is only stopped there.
    """
    mirror = getattr(service, "mirror", None)
    if mirror is None:
        return
    session_dir = mirror.folder.parent
    if aside := await asyncio.to_thread(copies_aside, session_dir, node_id):
        ids = {one for copy in aside for one in copy.session_ids}
        await _stop_there(service, node_id, ids)
    for copy in await asyncio.to_thread(waiting_copies, session_dir, node_id):
        if any(mirror.path_of(one).exists() for one in copy.session_ids):
            await asyncio.to_thread(copy_deleted, session_dir, copy)
            mirror.take_again(copy.session_ids)
            continue
        mirror.drop(copy.session_ids)
        await delete_copy(service, session_dir, copy)


async def _stop_there(service: Any, node: str, session_ids: Collection[str]) -> None:
    """End those of these deleted sessions that a machine still runs; their files stay."""
    try:
        if not service.service_for(node).knows_message_ids:
            # A machine from before the operations.
            running = {*graph_homes(service)}.intersection(session_ids)
            await older_worker.stop_there(service.host, node, running)
            return
        running = await service.node_call("sessions.live_facts", node=node)
        for session_id in {*running}.intersection(session_ids):
            args = {"session_id": session_id}
            for name, more in (
                ("sessions.stop", {"end_conversation": True}),
                ("sessions.records_sent", {}),
            ):
                await service.node_call(name, args | more, node=node, timeout=_SECONDS)
    except Exception as exc:  # noqa: BLE001 - what else it has to do is still asked
        logger.warning(
            "a machine did not stop a deleted session", node_id=node, error=str(exc)
        )


def copies_aside(session_dir: Path, node: str = "") -> list[WorkerCopy]:
    """The copies on ``node``, or on any machine, of deleted sessions that can still come
    back (blocking)."""
    return [
        WorkerCopy(str(one["node"]), tuple(one["session_ids"]))
        for entry in deleted_in(session_dir)
        for one in entry.about.get("copies") or ()
        if not node or one["node"] == node
    ]


def refuse_deleted(service: "MultiNodeTerrariumService") -> None:
    """Have the mirror take nothing of sessions whose deletion still waits, or can still
    be taken back."""
    mirror = service.mirror
    session_dir = mirror.folder.parent
    for copy in copies_aside(session_dir):
        mirror.drop(copy.session_ids, put_aside=True)
    for copy in waiting_copies(session_dir):
        mirror.drop(copy.session_ids)


__all__ = [
    "copies_aside",
    "delete_copy",
    "delete_session",
    "delete_team",
    "delete_waiting_copies",
    "describe",
    "describe_several",
    "describe_team",
    "is_connected",
    "mirror_of",
    "refuse_deleted",
    "shared_after",
    "with_joined",
]
