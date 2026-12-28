"""The models that a creature on another machine can start with."""

import asyncio
from collections.abc import Iterable
from typing import TYPE_CHECKING, Any

from kohakuterrarium.laboratory._internal.app.heard import while_heard
from kohakuterrarium.laboratory._internal.client import ServiceNotAvailableError
from kohakuterrarium.laboratory._internal.protocol import too_old
from kohakuterrarium.llm.presets.usable import UsableModel, usable_models
from kohakuterrarium.terrarium.multi_node.asking import ask_each
from kohakuterrarium.terrarium.multi_node.group.node import MODELS
from kohakuterrarium.terrarium.service.node.registry import NodeOperationError
from kohakuterrarium.utils.logging import get_logger

if TYPE_CHECKING:
    from kohakuterrarium.terrarium.multi_node.service import (
        MultiNodeTerrariumService,
    )

logger = get_logger(__name__)

MODELS_SECONDS = 8.0


async def models_on(
    service: "MultiNodeTerrariumService", machines: Iterable[str]
) -> dict[str, list[UsableModel] | str]:
    """The models of each machine, or why they are not known.

    A creature that the host has started there also gets what the host can lend; a model
    of the same name on that machine goes first.
    """
    lent = await asyncio.to_thread(usable_models, to_lend=True)

    async def ask(machine: str) -> Any:
        call = service.node_call(MODELS, {}, node=machine, timeout=MODELS_SECONDS)
        return await while_heard(service._host, machine, call)

    told: dict[str, list[UsableModel] | str] = {}
    for machine, answer in await ask_each((one, ask(one)) for one in machines):
        match answer:
            case NodeOperationError() | ServiceNotAvailableError():
                told[machine] = too_old(machine)
            case BaseException():
                logger.info("models not told", machine=machine, reason=str(answer))
                told[machine] = f"machine {machine!r} does not answer now"
            case _:
                own = [UsableModel.from_dict(one) for one in answer]
                names = {one.selector for one in own}
                told[machine] = own + [one for one in lent if one.selector not in names]
    return told


__all__ = ["models_on"]
