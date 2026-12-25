"""Notices when what answers a streamed request is not a model's service."""

import json
from collections.abc import AsyncIterator
from typing import Any

from kohakuterrarium.errors import ForeignAnswerError

_KEPT_BYTES = 4000


class FirstWords:
    """Keeps the start of a streamed answer, for the case that no event was in it.

    ``stream`` is the one of an SDK whose ``response`` holds the bytes; without
    such a response nothing is kept and :meth:`check` finds nothing.
    """

    def __init__(self, stream: Any) -> None:
        self._kept = b""
        self._response = getattr(stream, "response", None)
        read = getattr(self._response, "aiter_bytes", None)
        if read is None:
            self._response = None
            return

        async def noted(*args: Any, **kwargs: Any) -> AsyncIterator[bytes]:
            async for piece in read(*args, **kwargs):
                if len(self._kept) < _KEPT_BYTES:
                    self._kept += piece[:_KEPT_BYTES]
                yield piece

        self._response.aiter_bytes = noted

    def check(self) -> None:
        """Raise what an answer without any event was.

        Raises:
            ForeignAnswerError: a web page, nothing, or the error of a service.
        """
        if self._response is None:
            return
        text = self._kept.decode("utf-8", "replace").strip()
        body: Any = text
        try:
            body = json.loads(text)
        except ValueError:
            pass
        error = body.get("error") if isinstance(body, dict) else None
        code = error.get("code") if isinstance(error, dict) else None
        raise ForeignAnswerError(
            str(getattr(self._response, "url", "")),
            body,
            code if isinstance(code, int) and 400 <= code < 600 else None,
        )


__all__ = ["FirstWords"]
