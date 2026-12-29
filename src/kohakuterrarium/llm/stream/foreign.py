"""Notices when what answers a request is not a model's service, or not readable."""

import json
from collections.abc import AsyncIterator
from typing import Any

from kohakuterrarium.errors import ForeignAnswerError, UnreadableAnswerError
from kohakuterrarium.utils.secrets import mask_keys

_KEPT_BYTES = 4000
_TOLD_CHARS = 200


class FirstWords:
    """Keeps the start of a streamed answer, for the case that no event was in it.

    ``stream`` is the one of an SDK whose ``response`` holds the bytes; without
    such a response nothing is kept and :meth:`check` finds nothing.
    """

    def __init__(self, stream: Any) -> None:
        self._kept = b""
        self._stream = stream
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

    @property
    def text(self) -> str:
        """The start of the answer, empty when nothing came or was kept."""
        return self._kept.decode("utf-8", "replace").strip()

    async def events(self, address: str, key: str | None) -> AsyncIterator[Any]:
        """What the stream gives. ``address`` and ``key`` are those of the request.

        Raises:
            UnreadableAnswerError: an event in it is no JSON.
        """
        events = aiter(self._stream)
        while True:
            try:
                event = await anext(events)
            except StopAsyncIteration:
                return
            except json.JSONDecodeError as exc:
                raise unreadable(exc, address, key, self.text) from exc
            yield event

    def check(self) -> None:
        """Raise what an answer without any event was.

        Raises:
            ForeignAnswerError: a web page, nothing, or the error of a service.
        """
        if self._response is None:
            return
        text = self.text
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


def unreadable(
    exc: json.JSONDecodeError, address: str, key: str | None, came: str = ""
) -> UnreadableAnswerError:
    """The error that tells of what ``exc`` could not parse, or of all that ``came``
    when that was nothing. ``key`` is the one that the request carried."""
    text = " ".join((exc.doc.strip() or came).split())
    if key:
        text = text.replace(key, "***")
    text = mask_keys(text)
    cut = len(text) > _TOLD_CHARS
    return UnreadableAnswerError(address, f"{text[:_TOLD_CHARS]}…" if cut else text)


__all__ = ["FirstWords", "unreadable"]
