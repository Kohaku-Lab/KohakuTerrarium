"""``files.*``: list, read, change and send the files of this machine.

``private_closed`` keeps the node's own data closed, for a caller who is no operator;
a limited caller is held to the open folders anyway. ``here`` names the caller's own
places when the caller's host is this computer.
"""

import asyncio
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

from kohakuterrarium.core.hands import hands_of
from kohakuterrarium.errors import NotFoundError
from kohakuterrarium.llm.media.stored import (
    artifacts_folder,
    resolve_artifact_file,
)
from kohakuterrarium.studio.attach.workspace import files
from kohakuterrarium.studio.attach.workspace.names import find_files
from kohakuterrarium.studio.attach.workspace.source import read_part
from kohakuterrarium.studio.node.at_place.files import ask_page, save
from kohakuterrarium.studio.node.files import access, conversation
from kohakuterrarium.terrarium.service.node.registry import node_op, node_stream
from kohakuterrarium.terrarium.service.node.stream import NodePort
from kohakuterrarium.terrarium.service.open_folders import CallerPlaces
from kohakuterrarium.terrarium.service.service import LocalTerrariumService
from kohakuterrarium.utils.limits import current_limits


@node_op("files.tree")
async def tree(
    service: LocalTerrariumService, *, root: str, depth: int, private_closed: bool
) -> dict[str, Any]:
    await access.check(root, private_closed=private_closed)
    found = await files.get_file_tree(root, depth)
    judge = access.judge_for(private_closed)
    return await asyncio.to_thread(access.prune, found, judge)


@node_op("files.browse")
async def browse(
    service: LocalTerrariumService, *, path: str | None, private_closed: bool
) -> dict[str, Any]:
    """The folders in ``path``, or where to begin: home and the drives, or the open folders."""
    if path:
        await access.check(path, private_closed=private_closed)
    judge = access.judge_for(private_closed)
    limits = current_limits()
    if limits is None or limits.scope.everywhere:
        found = await files.browse_directories(path)
    else:
        found = await files.browse_open_folders(
            path, limits.scope.named, lambda one: bool(judge(one, "read"))
        )
    return await asyncio.to_thread(access.prune, found, judge)


@node_op("files.find")
async def find(
    service: LocalTerrariumService, *, root: str, query: str, private_closed: bool
) -> dict[str, Any]:
    await access.check(root, private_closed=private_closed)
    found = await find_files(root, query)
    judge = access.judge_for(private_closed)
    return await asyncio.to_thread(access.prune, found, judge)


@node_op("files.read")
async def read(
    service: LocalTerrariumService, *, path: str, private_closed: bool
) -> dict[str, Any]:
    await access.check(path, private_closed=private_closed)
    return await files.read_file(path)


@node_op("files.write")
async def write(
    service: LocalTerrariumService, *, path: str, content: str, private_closed: bool
) -> dict[str, Any]:
    await access.check(path, "write", private_closed=private_closed)
    return await files.write_file(path, content)


async def _check_whole(path: str, private_closed: bool) -> None:
    """Whether all of ``path`` may go, and the entry itself when it is a link."""
    await access.check(path, "whole", private_closed=private_closed)
    folder = await asyncio.to_thread(files.folder_of_link, path)
    if folder is not None:
        await access.check(folder, "write", private_closed=private_closed)


@node_op("files.rename")
async def rename(
    service: LocalTerrariumService,
    *,
    old_path: str,
    new_path: str,
    private_closed: bool,
) -> dict[str, Any]:
    await _check_whole(old_path, private_closed)
    await access.check(new_path, "write", private_closed=private_closed)
    return await files.rename_file(old_path, new_path)


@node_op("files.delete", job=True)
async def delete(
    service: LocalTerrariumService, *, path: str, private_closed: bool, progress: Any
) -> dict[str, Any]:
    await _check_whole(path, private_closed)
    return await files.delete_file(path)


@node_op("files.mkdir")
async def mkdir(
    service: LocalTerrariumService, *, path: str, private_closed: bool
) -> dict[str, Any]:
    await access.check(path, "write", private_closed=private_closed)
    return await files.make_directory(path)


@node_op("files.space")
async def space(
    service: LocalTerrariumService, *, path: str, private_closed: bool
) -> dict[str, Any]:
    await access.check(path, "write", private_closed=private_closed)
    return await files.free_space(path)


@node_op("files.part")
async def part(
    service: LocalTerrariumService,
    *,
    path: str,
    offset: int,
    size: int,
    private_closed: bool,
    within: str | None = None,
) -> dict[str, Any]:
    """A piece of a file from ``offset`` on, with the file's size and type."""
    await access.check(path, private_closed=private_closed)
    found = await files.find_file(path, within)
    return await asyncio.to_thread(read_part, found, offset, size)


@node_op("files.creature_text")
async def creature_text(
    service: LocalTerrariumService,
    *,
    creature_id: str,
    path: str,
    private_closed: bool,
    here: CallerPlaces | None = None,
) -> dict[str, Any]:
    """Read a text named in the conversation of ``creature_id``."""
    creature = service.engine.get_creature(creature_id)
    if hands := _elsewhere(creature, path):
        return await ask_page(hands, "text", folder=hands.place.folder, path=path)
    check = access.checker(private_closed, here=here)
    return await asyncio.to_thread(conversation.read_text, creature, path, check)


@node_op("files.creature_find")
async def creature_find(
    service: LocalTerrariumService,
    *,
    creature_id: str,
    path: str,
    limit: int | None,
    private_closed: bool,
    within: str | None = None,
    here: CallerPlaces | None = None,
) -> dict[str, Any]:
    """The full path and type of a file named in the conversation of ``creature_id``;
    ``elsewhere`` when it is not on this computer, but where the creature works.
    ``within`` refuses what does not lie in that folder."""
    creature = service.engine.get_creature(creature_id)
    if hands := _elsewhere(creature, path):
        asked = {"folder": hands.place.folder, "path": path, "limit": limit}
        asked |= {} if within is None else {"within": within}
        return {**await ask_page(hands, "named", **asked), "elsewhere": True}
    check = access.checker(private_closed, here=here)
    found = await asyncio.to_thread(
        conversation.find, creature, path, limit, check, within
    )
    return {"path": str(found[0]), "type": found[1]}


@node_op("files.creature_part")
async def creature_part(
    service: LocalTerrariumService,
    *,
    creature_id: str,
    path: str,
    offset: int,
    size: int,
    limit: int | None,
    private_closed: bool,
    within: str | None = None,
) -> dict[str, Any]:
    """:func:`part` of a file named in the conversation of ``creature_id``."""
    creature = service.engine.get_creature(creature_id)
    if hands := _elsewhere(creature, path):
        asked = {"folder": hands.place.folder, "path": path}
        asked |= {} if within is None else {"within": within}
        if not offset and limit is not None:
            await ask_page(hands, "named", limit=limit, **asked)
        return await ask_page(hands, "part", offset=offset, size=size, **asked)
    check = access.checker(private_closed)

    def read_it() -> dict[str, Any]:
        found, media_type = conversation.find(creature, path, limit, check, within)
        return {**read_part(found, offset, size), "type": media_type}

    return await asyncio.to_thread(read_it)


@node_op("files.session_part")
async def session_part(
    service: LocalTerrariumService,
    *,
    session_id: str,
    name: str,
    offset: int,
    size: int,
) -> dict[str, Any]:
    """:func:`part` of the artifact ``name`` of a session that runs here.

    One that has ended counts until all of it has been sent.
    """
    store = service.engine._session_stores.get(session_id)
    path = store.path if store else service.engine._ended_session(session_id)
    if path is None:
        raise NotFoundError(f"session {session_id!r} does not run here")

    def read_it() -> dict[str, Any]:
        folder = artifacts_folder(Path(path))
        return read_part(resolve_artifact_file(folder, name), offset, size)

    return await asyncio.to_thread(read_it)


def _elsewhere(creature: Any, path: str) -> Any:
    """What works at another place for ``creature``, when ``path`` is one of there: what
    its session keeps is here."""
    hands = hands_of(creature.agent)
    return None if conversation.is_artifact(path) else hands


async def _sent(port: NodePort) -> AsyncIterator[bytes]:
    """The bytes a caller sends in ``data`` frames until ``end``.

    Each frame is answered with ``taken`` once its bytes were used.
    """
    port.ready()
    while "data" in (frame := await port.receive()):
        yield frame["data"]
        await port.send({"taken": len(frame["data"])})


@node_stream("files.upload")
async def upload(
    service: LocalTerrariumService,
    port: NodePort,
    *,
    path: str,
    replace: bool,
    private_closed: bool,
) -> None:
    """Save the bytes of the ``data`` frames as ``path`` once ``end`` arrives.

    The last answer carries ``size``. A caller that leaves before ``end`` leaves no
    file behind.
    """
    await access.check(path, "write", private_closed=private_closed)
    await port.send(await files.upload_file(path, _sent(port), replace=replace))


@node_stream("files.creature_save")
async def creature_save(
    service: LocalTerrariumService,
    port: NodePort,
    *,
    creature_id: str,
    name: str,
    folder: str,
    private_closed: bool,
    here: CallerPlaces | None = None,
) -> None:
    """:func:`upload` of a new file into ``folder`` of ``creature_id``'s working directory.

    It gets a name not taken yet; the last answer also carries its ``path``.
    """
    creature = service.engine.get_creature(creature_id)
    if hands := hands_of(creature.agent):
        asked = {"folder": hands.place.folder, "inside": folder, "name": name}
        path = await ask_page(hands, "new_name", **asked)
        await port.send({**await save(hands, path, _sent(port)), "path": path})
        return
    check = access.checker(private_closed, "write", here)
    await port.send(
        await conversation.save_new(creature, name, _sent(port), check, folder)
    )


__all__ = [
    "creature_find",
    "creature_part",
    "creature_save",
    "creature_text",
    "delete",
    "mkdir",
    "part",
    "read",
    "rename",
    "session_part",
    "space",
    "tree",
    "upload",
    "write",
]
