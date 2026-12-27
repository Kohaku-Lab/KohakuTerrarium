"""One more request behind a conversation, which itself does not change.

It begins with the bytes of the request before it, so the provider reads that part
from its cache.
"""

from collections.abc import AsyncIterator
from typing import Any

from kohakuterrarium.llm.media.reference import session_media_scope
from kohakuterrarium.llm.stream.closing import closed_after
from kohakuterrarium.utils.limits import under


def message_marks(messages: list[dict[str, Any]]) -> list[int]:
    """One number for what each message says, which holds within this process."""
    return [_mark(message) for message in messages]


def _mark(value: Any) -> int:
    if isinstance(value, dict):
        try:
            # Most messages hold nothing but texts.
            return hash(tuple(value.items()))
        except TypeError:
            pass
    match value:
        case dict():
            return hash(tuple((key, _mark(one)) for key, one in value.items()))
        case list() | tuple():
            return hash(tuple(map(_mark, value)))
        case str() | int() | float() | None:
            return hash(value)
    return hash(repr(value))


async def still_sent(host: Any) -> int:
    """How many of the first messages of the controller ``host`` are those that its
    last request had."""
    same = 0
    for sent, now in zip(host.sent_marks, message_marks(await host.request_messages())):
        if sent != now:
            break
        same += 1
    return same


async def answer_beside(
    host: Any, llm: Any, messages: list[dict[str, Any]]
) -> AsyncIterator[str]:
    """Stream what ``llm`` answers to ``messages``, sent as the turns of ``host`` are."""
    asked: dict[str, Any] = {"provider_native_tools": host.sent_native or None}
    if host._is_native_mode:
        asked["tools"] = list(host._sent_tools) or None
    path = host.media_session_path or getattr(host.session_store, "path", None)
    with session_media_scope(path), under(host.limits):
        stream = llm.chat(messages, stream=True, **asked)
    async with closed_after(stream):
        while True:
            with session_media_scope(path), under(host.limits):
                try:
                    chunk = await anext(stream)
                except StopAsyncIteration:
                    return
            yield chunk


__all__ = ["answer_beside", "message_marks", "still_sent"]
