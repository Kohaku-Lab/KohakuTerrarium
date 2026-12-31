"""Whether a creature asks before it changes something, wherever it runs."""

import asyncio
from pathlib import Path
from typing import Any

import kohakuterrarium.builtins.plugins.permgate.asking as asking
from kohakuterrarium.errors import ConflictError
from kohakuterrarium.studio.node import operations
from kohakuterrarium.studio.setup import approvals
from kohakuterrarium.terrarium.multi_node.record import HOST_NODE
from kohakuterrarium.terrarium.service.node.registry import NodeOperationError
from kohakuterrarium.terrarium.service.service import TerrariumService

operations.load()


async def _settings(service: TerrariumService, creature_id: str) -> dict[str, Any]:
    """What Settings says to one creature; its machine knows the same after that."""
    if keeper := getattr(service, "host_settings", None):
        await keeper.bring_up_to_date(service.home_of(creature_id) or "")
    return await asyncio.to_thread(approvals.for_one)


async def asking_of(service: TerrariumService, creature_id: str) -> dict[str, Any]:
    """``asks`` (None for a creature that cannot), ``whose`` choice that is (``here``,
    ``settings`` or ``start``) and what ``settings`` say. ``ended`` is the ``question`` on
    which the user ended all asking, and its ``reach``, while that can be taken back."""
    settings = await _settings(service, creature_id)
    args = {"creature_id": creature_id, "settings": settings}
    try:
        told = await service.node_call("approvals.of_one", args, creature=creature_id)
    except NodeOperationError:
        # an older KT on its machine
        told = {"asks": None, "whose": "", "settings": settings["ask"]}
    return {**told, "ended": await _ended(service, creature_id)}


def _kept_here(service: TerrariumService, creature_id: str) -> Path | None:
    """The file of this computer that a creature of another machine answers to."""
    keeper = getattr(service, "host_settings", None)
    if keeper is None or service.home_of(creature_id) in (None, HOST_NODE):
        return None
    return keeper.choice_file()


async def _ended(service: TerrariumService, creature_id: str) -> dict[str, Any] | None:
    if (file := _kept_here(service, creature_id)) is None:
        args = {"creature_id": creature_id}
        try:
            told = await service.node_call(
                "approvals.ended", args, creature=creature_id
            )
        except NodeOperationError:
            # an older KT on its machine
            return None
    else:
        question = await asyncio.to_thread(asking.ended_with, file)
        told = {"question": question, "reach": asking.reach_in(file)}
    return told if told["question"] else None


async def choose_asking(
    service: TerrariumService, creature_id: str, choice: str
) -> dict[str, Any]:
    """Have it ``ask``, go ahead (``free``) or do as ``settings`` say, for good."""
    settings = await _settings(service, creature_id)
    told = await service.node_call(
        "approvals.choose_for_one",
        {"creature_id": creature_id, "choice": choice, "settings": settings},
        creature=creature_id,
    )
    return {**told, "ended": await _ended(service, creature_id)}


async def ask_as_before(
    service: TerrariumService, creature_id: str, question: str
) -> dict[str, Any]:
    """Take back the "never ask again" that was said on ``question``: whoever asked before
    asks again. Answers like ``asking_of``."""
    if (file := _kept_here(service, creature_id)) is not None:
        done = await asyncio.to_thread(asking.go_back, file, question)
    else:
        args = {"creature_id": creature_id, "question": question}
        done = await service.node_call("approvals.go_back", args, creature=creature_id)
    if not done:
        raise ConflictError("Something else was chosen since; Settings has it")
    return await asking_of(service, creature_id)


__all__ = ["ask_as_before", "asking_of", "choose_asking"]
