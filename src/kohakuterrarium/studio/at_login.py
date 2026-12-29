"""Which connected machines join again when their user logs in."""

from collections.abc import Collection
from typing import Any
from weakref import WeakKeyDictionary

from kohakuterrarium.terrarium.service.service import TerrariumService

ANSWER_SECONDS = 5.0

# What each machine said last, shown while it is away.
_said: WeakKeyDictionary[Any, dict[str, dict[str, Any]]] = WeakKeyDictionary()


async def states(service: TerrariumService) -> dict[str, dict[str, Any]]:
    """The state of every machine that ever answered, by name."""
    answers = await service.node_call_each(
        "login.state", timeout=ANSWER_SECONDS, soon=True
    )
    answers.pop(service.node_id, None)
    said = _said.setdefault(service, {})
    said.update(answers)
    return dict(said)


async def switch(service: TerrariumService, node: str, on: bool) -> dict[str, Any]:
    """Switch it on ``node`` and return what holds then."""
    now = await service.node_call(
        "login.switch", {"on": on}, node=node, timeout=ANSWER_SECONDS
    )
    _said.setdefault(service, {})[node] = now
    return now


async def renew_token(
    service: TerrariumService, token: str, nodes: Collection[str]
) -> None:
    """Give the machines ``nodes``, which came with a token, the one of their next start."""
    await service.node_call_each(
        "login.renew_token", {"token": token}, nodes=nodes, timeout=ANSWER_SECONDS
    )


__all__ = ["renew_token", "states", "switch"]
