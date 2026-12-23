"""Ask several workers at once, so that a stuck one does not hold up the others."""

import asyncio
from collections.abc import Awaitable, Hashable, Iterable
from typing import Any

from kohakuterrarium.laboratory._internal.client import RequestTimeoutError


async def ask_each(
    requests: Iterable[tuple[Hashable, Awaitable[Any]]],
    *,
    within: float | None = None,
) -> list[tuple[Any, Any]]:
    """Await all ``requests`` together; each key comes with its answer or exception.

    One without an answer after ``within`` seconds comes with a
    ``RequestTimeoutError``.
    """
    requests = list(requests)

    async def one(request: Awaitable[Any]) -> Any:
        try:
            return await asyncio.wait_for(request, within)
        except RequestTimeoutError:
            raise
        except asyncio.TimeoutError as exc:
            raise RequestTimeoutError(f"no answer within {within}s") from exc

    answers = await asyncio.gather(
        *(one(request) for _, request in requests), return_exceptions=True
    )
    return [(key, answer) for (key, _), answer in zip(requests, answers)]


__all__ = ["ask_each"]
