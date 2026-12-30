"""Delete a pearl from the copies that other machines have of its session.

Each is a note in the session folder until its machine did it, so it also happens
when that machine is away now and after a restart of this computer.
"""

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any

from kohakuterrarium.laboratory.delivery.shelf import host_line
from kohakuterrarium.session.machines.holder import HOST_NODE
from kohakuterrarium.session.pearls.deletion import (
    follow_deletion,
    record_hidden,
    show_hidden,
)
from kohakuterrarium.session.readonly.metadata import read_session_meta
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.lifecycle.open import close_owned, open_owned_store
from kohakuterrarium.studio.sessions.deleting import is_connected, mirror_of
from kohakuterrarium.studio.sessions.summary.edit import reindex
from kohakuterrarium.terrarium.multi_node.record import record_of
from kohakuterrarium.utils.logging import get_logger

if TYPE_CHECKING:
    from kohakuterrarium.terrarium.multi_node.service import (
        MultiNodeTerrariumService,
    )

logger = get_logger(__name__)

_LINE = "pearl_deletions"
_SECONDS = 60.0


@dataclass(frozen=True)
class PearlCopy:
    """A deleted pearl that ``node`` has in its copy of a session.

    ``version_id`` names the record of the deletion, the same in every copy.
    """

    node: str
    session_ids: tuple[str, ...]
    creature: str
    pearl_id: str
    version_id: str


async def delete_waiting_pearls(
    service: "MultiNodeTerrariumService", node_id: str
) -> None:
    """Have a machine that joined delete the pearls that were deleted meanwhile."""
    if (mirror := getattr(service, "mirror", None)) is None:
        return
    session_dir = mirror.folder.parent
    for number, copy in await asyncio.to_thread(_waiting, session_dir, node_id):
        await delete_there(service, session_dir, copy, number)


async def delete_there(
    service: Any, session_dir: Path, copy: PearlCopy, number: int | None
) -> bool:
    """Have a machine delete the pearl and drop its note; False when that has to wait."""
    mirror = mirror_of(service, session_dir)
    if mirror is None or not is_connected(service, copy.node):
        return False
    asked = asdict(copy) | {"session_ids": list(copy.session_ids)}
    del asked["node"]
    try:
        found = await service.node_call(
            "sessions.delete_pearl_copies", asked, node=copy.node, timeout=_SECONDS
        )
        if not found["had_it"]:
            await _settle_here(mirror, copy, recorded=found["copies"] > 0)
    except Exception as exc:  # noqa: BLE001 - rejoined.keep_deleting tries it again
        record_of(service).not_deleted[copy.node].set()
        logger.warning(
            "a machine did not delete a pearl from its copy of a session",
            node_id=copy.node,
            session_ids=list(copy.session_ids),
            error=str(exc),
        )
        return False
    if number is not None:
        await asyncio.to_thread(_done, session_dir, number)
    return True


async def _settle_here(mirror: Any, copy: PearlCopy, *, recorded: bool) -> None:
    """Expect no record of that machine any more: it has no such pearl.

    ``recorded`` says that its own records tell why; else they are written here.
    """
    for path in {mirror.path_of(one) for one in copy.session_ids}:
        if not path.exists() or await asyncio.to_thread(owner_of, path) != copy.node:
            continue
        async with writer_of(path, mirror, copy.session_ids) as store:
            if recorded:
                await store.run(show_hidden, store, copy.version_id)
            else:
                await store.run(record_hidden, store)
            await reindex(store)


@asynccontextmanager
async def writer_of(
    path: Path, mirror: Any, ids: tuple[str, ...]
) -> AsyncIterator[SessionStore]:
    """The one store that writes ``path``.

    That is the mirror's for the copy of another machine, whose last words may
    still arrive.
    """
    file = path.resolve()
    mirrored = [one for one in ids if mirror and mirror.path_of(one).resolve() == file]
    for session_id in mirrored:
        mirror.release(session_id)
    if mirrored:
        try:
            yield mirror.store_for(mirrored[0])
        finally:
            mirror.release(mirrored[0])
        return
    store = await open_owned_store(SessionStore, path, writer_lock=True)
    try:
        yield store
    finally:
        await close_owned(store)


async def delete_in_mirror(
    mirror: Any, path: Path, ids: tuple[str, ...], what: dict[str, str], made: Any
) -> None:
    """Delete a pearl from the copy of a session that runs on another machine.

    ``made`` is what that machine recorded of it, None when it did not say.
    """
    file = path.resolve()
    for session_id in ids:
        mirrored = mirror is not None and mirror.path_of(session_id).resolve() == file
        if mirrored and file.exists():
            store = mirror.store_for(session_id)
            args = what["creature"], what["pearl_id"], what["version_id"], made
            await store.run(follow_deletion, store, *args)
            await reindex(store)
            return


async def away_machine(service: Any, path: Path) -> str:
    """The machine that goes on with a saved session, while it is not connected."""
    owner = await asyncio.to_thread(owner_of, path)
    return "" if not owner or is_connected(service, owner) else owner


def owner_of(path: Path) -> str:
    """The other machine that goes on with a saved session, if one does."""
    node = str(read_session_meta(path, keys=("on_node",)).get("on_node") or "")
    return "" if node == HOST_NODE else node


def note_copy(session_dir: Path, copy: PearlCopy) -> int | None:
    with host_line(session_dir, _LINE) as notes:
        return notes.put(asdict(copy))


def _waiting(session_dir: Path, node: str) -> list[tuple[int, PearlCopy]]:
    with host_line(session_dir, _LINE) as notes:
        found = [(one.number, one.message) for one in notes.everything()]
    return [
        (number, PearlCopy(**{**row, "session_ids": tuple(row["session_ids"])}))
        for number, row in found
        if row["node"] == node
    ]


def _done(session_dir: Path, number: int) -> None:
    with host_line(session_dir, _LINE) as notes:
        notes.take_off(number)


__all__ = [
    "PearlCopy",
    "away_machine",
    "delete_in_mirror",
    "delete_there",
    "delete_waiting_pearls",
    "note_copy",
    "owner_of",
    "writer_of",
]
