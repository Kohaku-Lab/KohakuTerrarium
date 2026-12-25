"""Ask several workers at once, so that a stuck one does not hold up the others."""

import asyncio
from collections.abc import Awaitable, Callable, Hashable, Iterable
from typing import Any

from kohakuterrarium.laboratory._internal.client import RequestTimeoutError
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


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


async def first_fit(
    requests: Iterable[tuple[Hashable, Awaitable[Any]]], fits: Callable[[Any], bool]
) -> Any:
    """The key of the first answer that fits; None once all are there and none does."""

    async def one(key: Hashable, request: Awaitable[Any]) -> tuple[Any, bool]:
        return key, fits(await request)

    tasks = [asyncio.ensure_future(one(*each)) for each in requests]
    try:
        for ended in asyncio.as_completed(tasks):
            try:
                key, does_fit = await ended
            except Exception as exc:  # noqa: BLE001 - another one may have it
                logger.debug("no answer", error=str(exc))
                continue
            if does_fit:
                return key
        return None
    finally:
        for task in tasks:
            task.cancel()


__all__ = ["ask_each", "first_fit"]
