"""The raising of creatures for a server: it runs on the node of the creatures.

``at`` says which creature: the arguments of
:class:`~kohakuterrarium.studio.raising.sessions.Raising`.
"""

import asyncio
from pathlib import Path
from typing import Any

from kohakuterrarium.core.config.load import find_config_file
from kohakuterrarium.errors import InvalidRequestError
from kohakuterrarium.packages.resolve import resolve_any_path
from kohakuterrarium.studio.raising import sessions
from kohakuterrarium.studio.raising.faces import (
    faces_given,
    picked_there,
    records_of,
)
from kohakuterrarium.studio.raising.sessions import KEEPER, TRIAL, Raising
from kohakuterrarium.terrarium.service.node.registry import node_op

_KINDS = (TRIAL, KEEPER)


def _known(kind: str) -> str:
    if kind not in _KINDS:
        raise InvalidRequestError(f"There is no session {kind!r} of a creature")
    return kind


@node_op("raising.look")
async def look(service: Any, *, at: dict[str, str]) -> dict[str, Any]:
    return await Raising(service, **at).look()


@node_op("raising.marks")
async def marks(service: Any, *, creatures: str) -> dict[str, str]:
    return await sessions.marks(service, creatures)


@node_op("raising.open")
async def open_session(
    service: Any, *, at: dict[str, str], kind: str, grows: bool = False
) -> dict:
    """Load the trial or the keeper; the answer is that of :func:`look`.

    ``grows`` says that the page shows teams, so that the keeper may make one.
    """
    raising = Raising(service, **at)
    if grows:
        await raising.show_teams()
    await raising.open(_known(kind))
    return await raising.look()


@node_op("raising.load_saved")
async def load_saved(service: Any, *, path: str) -> bool:
    """Load the trial or the keeper saved in the file ``path``; False when it is neither."""
    return await sessions.load_saved(service, path)


@node_op("raising.start_over")
async def start_over(service: Any, *, at: dict[str, str], kind: str) -> dict[str, Any]:
    raising = Raising(service, **at)
    await raising.start_over(_known(kind))
    return await raising.look()


@node_op("raising.work_in")
async def work_in(service: Any, *, at: dict[str, str], folder: str) -> dict[str, Any]:
    raising = Raising(service, **at)
    await raising.work_in(folder)
    return await raising.look()


@node_op("raising.show")
async def show(service: Any, *, at: dict[str, str], what: str) -> None:
    await Raising(service, **at).show(what)


@node_op("raising.wake")
async def wake(
    service: Any, *, at: dict[str, str], trigger: str, creature: str = ""
) -> dict[str, Any]:
    raising = Raising(service, **at)
    await raising.wake(trigger, creature)
    return await raising.look()


@node_op("raising.give")
async def give(service: Any, *, at: dict[str, str], values: dict[str, str]) -> dict:
    raising = Raising(service, **at)
    await raising.give(values)
    return await raising.look()


@node_op("raising.before")
async def before(
    service: Any, *, at: dict[str, str], member: str = ""
) -> dict[str, Any]:
    return await Raising(service, **at).compared_before(member)


@node_op("raising.restore")
async def restore(
    service: Any,
    *,
    at: dict[str, str],
    files: list[str],
    member: str = "",
    talk: bool = False,
) -> dict:
    raising = Raising(service, **at)
    await raising.restore(files, member, talk)
    return await raising.look()


@node_op("raising.generations")
async def generations(service: Any, *, at: dict[str, str]) -> dict[str, Any]:
    return await Raising(service, **at).generations()


@node_op("raising.go_back")
async def go_back(
    service: Any, *, at: dict[str, str], generation: str, member: str = ""
) -> dict:
    raising = Raising(service, **at)
    await raising.go_back(generation, member)
    await raising.end_comparison()
    return await raising.look()


@node_op("raising.compare")
async def compare(
    service: Any, *, at: dict[str, str], left: str, right: str, without: str = ""
) -> dict:
    raising = Raising(service, **at)
    await raising.compare(left, right, without)
    return await raising.look()


@node_op("raising.say_to_both")
async def say_to_both(service: Any, *, at: dict[str, str], messages: list[str]) -> dict:
    raising = Raising(service, **at)
    await raising.say_to_both(messages)
    return await raising.look()


@node_op("raising.end_comparison")
async def end_comparison(service: Any, *, at: dict[str, str]) -> dict[str, Any]:
    raising = Raising(service, **at)
    await raising.end_comparison()
    return await raising.look()


@node_op("raising.begun")
async def begun(service: Any, *, at: dict[str, str], wish: str) -> None:
    await Raising(service, **at).begun(wish)


@node_op("raising.rename")
async def rename(
    service: Any,
    *,
    at: dict[str, str],
    name: str,
    description: str = "",
    member: str = "",
) -> dict[str, Any]:
    raising = Raising(service, **at)
    await raising.rename(name, description, member)
    return await raising.look()


@node_op("raising.add_creature")
async def add_creature(
    service: Any,
    *,
    at: dict[str, str],
    name: str,
    description: str = "",
    uses: str = "",
    channels: list[str] | None = None,
) -> dict[str, Any]:
    """Raise one creature more; the answer names the folder of the team."""
    raising = Raising(service, **at)
    await raising.add_creature(name, description, uses, channels or [])
    return {**await raising.look(), "folder": str(raising.folder)}


@node_op("raising.remove_creature")
async def remove_creature(
    service: Any, *, at: dict[str, str], name: str
) -> dict[str, Any]:
    """Take one out; the answer names the folder of what is raised then."""
    raising = Raising(service, **at)
    await raising.remove_creature(name)
    return {**await raising.look(), "folder": str(raising.folder)}


@node_op("raising.back_to_one")
async def back_to_one(
    service: Any, *, at: dict[str, str], as_before: bool = True
) -> dict[str, Any]:
    """Raise only the creature again that the team grew from; the answer as above."""
    raising = Raising(service, **at)
    await raising.back_to_one(as_before)
    return {**await raising.look(), "folder": str(raising.folder)}


@node_op("raising.went_out")
async def went_out(service: Any, *, ref: str, folder: str) -> None:
    """The creature or the team at ``ref`` was sent to another machine, into a folder of
    the name ``folder``."""
    source = await asyncio.to_thread(_folder_of, ref)
    records = await records_of(service.engine)
    if records.went_out(source, folder):
        await asyncio.to_thread(records.save)


@node_op("raising.picked_there")
async def picked(service: Any, *, place: str, name: str, look: str) -> None:
    """The user chose a picture for the creature ``name`` of another machine, which is
    made of ``place`` there."""
    await picked_there(service.engine, place, name, look)


def _folder_of(ref: str) -> Path:
    found = resolve_any_path(ref)
    return found.parent if found.is_file() else found


@node_op("raising.faces")
async def faces(service: Any, *, ref: str) -> dict[str, str]:
    """The pictures of the creature or the team whose config or recipe is at ``ref``, by
    name, "" for a creature; none when Studio never showed it."""

    return await Raising(service, await asyncio.to_thread(_folder_of, ref)).faces()


@node_op("raising.looks")
async def looks(service: Any, *, creatures: str) -> dict[str, str]:
    """The picture of every creature in the folder ``creatures``, by the names of their
    folders; one that was never shown gets its own."""

    def those() -> list[Path]:
        folder = Path(creatures)
        inside = sorted(folder.iterdir()) if folder.is_dir() else []
        return [one for one in inside if one.is_dir() and find_config_file(one)]

    found = {}
    for one in await asyncio.to_thread(those):
        found |= {one.name: (await Raising(service, one).faces(first=True))[""]}
    return found


@node_op("raising.copied")
async def copied(service: Any, *, source: str, copy: str) -> None:
    """The creature in the folder ``copy`` is that of ``source`` in another place."""
    records = await records_of(service.engine)
    if look := records.look(source):
        records.keep_look(copy, look)
        await asyncio.to_thread(records.save)


@node_op("raising.given")
async def given(service: Any, *, source: str, given: str) -> None:
    """The creatures in the folder ``given`` go to somebody else, made of those in
    ``source``."""
    await faces_given(service.engine, Path(source), Path(given))


@node_op("raising.forget")
async def forget(service: Any, *, at: dict[str, str]) -> dict[str, Any] | None:
    return await Raising(service, **at).forget()


@node_op("raising.remember")
async def remember(service: Any, *, at: dict[str, str], known: dict[str, Any]) -> None:
    await Raising(service, **at).remember(known)


__all__ = [
    "add_creature",
    "back_to_one",
    "before",
    "begun",
    "compare",
    "copied",
    "end_comparison",
    "faces",
    "forget",
    "generations",
    "give",
    "go_back",
    "load_saved",
    "given",
    "look",
    "looks",
    "marks",
    "open_session",
    "remove_creature",
    "remember",
    "rename",
    "restore",
    "say_to_both",
    "show",
    "start_over",
    "wake",
    "work_in",
]
