"""The raising of creatures for a server: it runs on the node of the creatures.

``at`` says which creature: the arguments of
:class:`~kohakuterrarium.studio.raising.sessions.Raising`.
"""

from typing import Any

from kohakuterrarium.errors import InvalidRequestError
from kohakuterrarium.studio.raising import sessions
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
async def open_session(service: Any, *, at: dict[str, str], kind: str) -> dict:
    """Load the trial or the keeper; the answer is that of :func:`look`."""
    raising = Raising(service, **at)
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


@node_op("raising.wake")
async def wake(service: Any, *, at: dict[str, str], trigger: str) -> dict[str, Any]:
    raising = Raising(service, **at)
    await raising.wake(trigger)
    return await raising.look()


@node_op("raising.give")
async def give(service: Any, *, at: dict[str, str], values: dict[str, str]) -> dict:
    raising = Raising(service, **at)
    await raising.give(values)
    return await raising.look()


@node_op("raising.before")
async def before(service: Any, *, at: dict[str, str]) -> dict[str, Any]:
    return await Raising(service, **at).compared_before()


@node_op("raising.restore")
async def restore(service: Any, *, at: dict[str, str], files: list[str]) -> dict:
    raising = Raising(service, **at)
    await raising.restore(files)
    return await raising.look()


@node_op("raising.generations")
async def generations(service: Any, *, at: dict[str, str]) -> dict[str, Any]:
    return await Raising(service, **at).generations()


@node_op("raising.go_back")
async def go_back(service: Any, *, at: dict[str, str], generation: str) -> dict:
    raising = Raising(service, **at)
    await raising.go_back(generation)
    await raising.end_comparison()
    return await raising.look()


@node_op("raising.compare")
async def compare(service: Any, *, at: dict[str, str], left: str, right: str) -> dict:
    raising = Raising(service, **at)
    await raising.compare(left, right)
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
    service: Any, *, at: dict[str, str], name: str, description: str = ""
) -> dict[str, Any]:
    raising = Raising(service, **at)
    await raising.rename(name, description)
    return await raising.look()


@node_op("raising.forget")
async def forget(service: Any, *, at: dict[str, str]) -> None:
    await Raising(service, **at).forget()


__all__ = [
    "before",
    "begun",
    "compare",
    "end_comparison",
    "forget",
    "generations",
    "give",
    "go_back",
    "load_saved",
    "look",
    "marks",
    "open_session",
    "rename",
    "restore",
    "say_to_both",
    "start_over",
    "wake",
    "work_in",
]
