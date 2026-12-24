"""Answer the requests that are still open when the server ends."""

import asyncio

from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

_ENDS = "KT is stopping or starting again."


class CutRequestMiddleware:
    """Answers 503 to a request that the end of the server cancels, so callers try again.

    Runs outside all others, for only here nothing else waits for the request any more.
    """

    def __init__(self, app: ASGIApp) -> None:
        self._app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self._app(scope, receive, send)
            return
        started = False

        async def noted(message: Message) -> None:
            nonlocal started
            started = True
            await send(message)

        try:
            await self._app(scope, receive, noted)
        except asyncio.CancelledError:
            if started:
                raise
            answer = JSONResponse(
                {"detail": _ENDS}, status_code=503, headers={"Retry-After": "2"}
            )
            await answer(scope, receive, send)


__all__ = ["CutRequestMiddleware"]
