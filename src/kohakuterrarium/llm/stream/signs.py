"""Signs a model service gives before the first word of its answer.

The controller observes them to say what a request waits for. A provider tells
that its request is out, that the service works, that the model thinks and that a
service which did not answer is asked again; the hooks of :func:`sign_hooks` tell
the first two for a client of httpx.
"""

import asyncio
import sys
from collections.abc import AsyncIterator, Callable
from contextvars import ContextVar
from dataclasses import dataclass
from enum import Enum
from typing import Any

from kohakuterrarium.utils.async_utils import Bound, Setting
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


class Sign(Enum):
    """What is known of a request that has no answer yet."""

    SENDING = "sending"
    SENT = "sent"
    WORKS = "works"
    THINKS = "thinks"


@dataclass(frozen=True)
class Again:
    """The service did not answer: try ``attempt`` of ``of`` follows by itself."""

    attempt: int
    of: int


_observer: ContextVar[tuple | None] = ContextVar("service_sign_observer", default=None)


def sign_observer(callback: Callable[[Sign | Again], None]) -> Setting:
    """What :func:`observe_signs` sets."""
    return _observer, (asyncio.current_task(), callback)


def observe_signs(callback: Callable[[Sign | Again], None]) -> Bound:
    """Hear the signs of a request that runs in the calling task."""
    return Bound(sign_observer(callback))


def _observed() -> Callable[[Sign | Again], None] | None:
    observer = _observer.get()
    if observer is None or observer[0] is not asyncio.current_task():
        return None
    return observer[1]


def tell_sign(sign: Sign | Again) -> None:
    """Tell ``sign`` to who observes this request; without one nothing happens."""
    callback = _observed()
    if callback is None:
        return
    try:
        callback(sign)
    except Exception:
        logger.warning("Observer of a model service failed", exc_info=True)


def tell_again(attempt: int, of: int) -> None:
    """Tell that the request goes out again by itself, for the ``attempt``-th time of ``of``."""
    tell_sign(Again(attempt, of))


async def _trace(event: str, info: dict[str, Any]) -> None:
    if event.endswith("send_request_body.complete"):
        tell_sign(Sign.SENT)


async def _goes_out(request: Any) -> None:
    if _observed() is None:
        return
    tell_sign(Sign.SENDING)
    request.extensions = {"trace": _trace, **request.extensions}


async def _comes_in(response: Any) -> None:
    if _observed() is None or response.status_code >= 400:
        return
    library = sys.modules[type(response).__module__.partition(".")[0]]
    source = response.stream

    class Heard(library.AsyncByteStream):
        """The bytes of the answer, each piece told as a sign."""

        async def __aiter__(self) -> AsyncIterator[bytes]:
            async for piece in source:
                tell_sign(Sign.WORKS)
                yield piece

        async def aclose(self) -> None:
            await source.aclose()

    response.stream = Heard()


def sign_hooks(**more: list[Any]) -> dict[str, list[Any]]:
    """``event_hooks`` for a client of httpx; ``more`` are others for the same client."""
    return {
        "request": [_goes_out, *more.get("request", [])],
        "response": [_comes_in, *more.get("response", [])],
    }


__all__ = ["Again", "Sign", "observe_signs", "sign_hooks", "tell_again", "tell_sign"]
