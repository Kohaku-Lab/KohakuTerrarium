"""Look up the model names of many creatures together, off the event loop."""

import asyncio
from collections.abc import AsyncIterator, Iterable
from contextlib import asynccontextmanager
from typing import Any

from kohakuterrarium.core.agent.model import AgentModelMixin
from kohakuterrarium.core.agent.model_name import find_model_name, nameless
from kohakuterrarium.utils.file.look import one_look
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


@asynccontextmanager
async def model_names_read(creatures: Iterable[Any]) -> AsyncIterator[None]:
    """Inside the block the status of ``creatures`` reads no model settings.

    Creatures that ask for the same model share one lookup. One without a model
    is looked up again by the next block, so a new default is seen there.
    """
    waiting = []
    for creature in creatures:
        agent = getattr(creature, "agent", None)
        if isinstance(agent, AgentModelMixin):
            request = agent.model_request()
            if request is not None:
                waiting.append((agent, request, agent.llm))
    if not waiting:
        yield
        return
    found = await asyncio.to_thread(_find_all, [request for _, request, _ in waiting])
    without = []
    for (agent, request, llm), name in zip(waiting, found, strict=True):
        # The agent may have changed its model during the lookup.
        if agent.llm is llm and agent.model_request() == request:
            if not agent.name_model(name):
                without.append(agent)
    with nameless(without):
        yield


def _find_all(requests: list[dict[str, Any]]) -> list[str]:
    names: dict[str, str] = {}
    with one_look():
        for request in requests:
            key = repr(request)
            if key not in names:
                try:
                    names[key] = find_model_name(request)
                except Exception as e:
                    logger.warning(
                        "Model name lookup failed", error=str(e), exc_info=True
                    )
                    names[key] = ""
    return [names[repr(request)] for request in requests]


__all__ = ["model_names_read"]
