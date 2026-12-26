"""Measure the next model request, and make one anew that was refused for its length."""

import json
from typing import Any, NamedTuple

from kohakuterrarium.core.compact.splice import latest_user_index
from kohakuterrarium.core.conversation.elide import (
    CHARS_PER_TOKEN,
    estimate_messages_tokens,
)
from kohakuterrarium.core.conversation.locator import is_summary_message
from kohakuterrarium.core.conversation.text_size import closer_tokens
from kohakuterrarium.llm.base import ToolSchema
from kohakuterrarium.llm.cost import cached_in
from kohakuterrarium.llm.media.played import (
    PLAYED,
    first_played,
    kind_of,
    played_to,
    played_tokens,
)
from kohakuterrarium.llm.message import ImagePart
from kohakuterrarium.llm.room import PICTURE_TOKENS, Room, room_of
from kohakuterrarium.llm.senses import Senses, senses_of

# No estimate is more than so many times too high.
_LEAST_SCALE = 0.5


class PromptMeasure(NamedTuple):
    """A provider-reported prompt size and the messages that bound its prompt."""

    head: Any
    reply: Any
    prompt_tokens: int
    # Of these, how many the provider read from its cache and how many it wrote there.
    read: int = 0
    written: int = 0


def _head(conversation: Any) -> Any:
    """The mark of the first message after the system prompt; a new history has another."""
    messages = conversation.get_messages()
    return messages[1].mark if len(messages) > 1 else None


def note_request(host: Any) -> None:
    """Remember which history the request has that goes out now, when and to whom."""
    host._sent_head = _head(host.conversation)
    if callable(elapsed := getattr(host, "elapsed", None)):
        host.sent_at, host.sent_to = elapsed(), host.llm


def compacted_since_sent(host: Any) -> bool:
    """Whether a summary took the place of messages that the last request had."""
    head = _head(host.conversation)
    is_new = getattr(host, "_sent_head", head) is not head
    return is_new and is_summary_message(host.conversation.get_messages()[1])


def record_prompt_usage(host: Any, reply: Any, usage: dict | None) -> None:
    """Keep the size a provider reported for the request that ``reply`` answered."""
    tokens = int((usage or {}).get("prompt_tokens") or 0)
    if tokens > 0 and reply is not None:
        host._measured_prompt = PromptMeasure(
            host._sent_head, reply, tokens, *cached_in(usage)
        )


def _unestimated(host: Any, messages: list[Any], tools: bool) -> int:
    """What the text of ``messages`` does not tell, and in a small context the tool list."""
    size = sum(sizes_beside_text(host, messages))
    is_small = room_of(getattr(host, "llm", None)).small
    return size + (_tool_tokens(host) if tools and is_small else 0)


def sizes_beside_text(host: Any, messages: list[Any]) -> list[int]:
    """What each of ``messages`` takes beside its text: its sounds and videos.

    Pictures count too in a small context; in a large one they do not decide what fits.
    """
    llm = getattr(host, "llm", None)
    senses = senses_of(llm)
    sizes = _recorded(messages, senses)
    if not (senses.pictures and room_of(llm).small):
        return sizes
    pictures = map(_pictures, messages)
    return [size + PICTURE_TOKENS * count for size, count in zip(sizes, pictures)]


def _recorded(messages: list[Any], senses: Senses) -> list[int]:
    """About what the sounds and videos given in each of ``messages`` take."""
    sizes = [0] * len(messages)
    played = []
    for at, message in enumerate(messages):
        for given in message.content if isinstance(message.content, list) else ():
            parts = (getattr(given, "shown", None) or {}).get("parts") or ()
            played += [(at, part) for part in played_to(parts, senses.played)]
            shown = [one for one in parts if kind_of(one) not in senses.played]
            if senses.pictures:
                frames = (part.get("meta", {}).get("frames") or () for part in shown)
                sizes[at] += PICTURE_TOKENS * sum(map(len, frames))
    first = first_played(part for _, part in played)
    for at, part in played[first:]:
        sizes[at] += played_tokens([part], senses.played)
    return sizes


def _pictures(message: Any) -> int:
    """The pictures of a message, those that stand for the pages of a file too."""
    content = message.as_sent().content
    count = 0
    for part in content if isinstance(content, list) else ():
        shown = (getattr(part, "shown", None) or {}).get("parts") or ()
        count += isinstance(part, ImagePart)
        count += sum(one["type"] == "image_url" for one in shown)
    return count


def counted_tokens(host: Any) -> int:
    """The last measured prompt plus an estimate of what followed it.

    0 when no request with the present history was measured.
    """
    messages = host.conversation.get_messages()
    measured = getattr(host, "_measured_prompt", None)
    if measured is None or _head(host.conversation) is not measured.head:
        return 0
    for index in range(len(messages) - 1, 0, -1):
        if messages[index].is_same(measured.reply):
            newer = messages[index:]
            size = measured.prompt_tokens + estimate_messages_tokens(newer)
            return size + _unestimated(host, newer, tools=False)
    return 0


def measured_prompt(host: Any) -> PromptMeasure | None:
    """What the provider told of the last request, while the history is that of it."""
    return host._measured_prompt if counted_tokens(host) else None


def never_counted(host: Any) -> bool:
    """Whether the service of ``host`` told the size of no request yet."""
    return getattr(host, "_measured_prompt", None) is None


def request_tokens(host: Any) -> int:
    """Size of ``host``'s next request, estimated when it cannot be counted."""
    if counted := counted_tokens(host):
        return counted
    messages = host.conversation.get_messages()
    size = estimate_messages_tokens(messages) + _pinned_tokens(host)
    return size + _unestimated(host, messages, tools=True)


def history_tokens(host: Any, messages: list[Any]) -> int:
    """The estimated tokens of ``messages``, with what they take beside their text."""
    return estimate_messages_tokens(messages) + sum(sizes_beside_text(host, messages))


def history_scale(host: Any, size: int) -> float:
    """How many tokens one estimated token of the history is, in a request of ``size``.

    Not every message says all that is sent with it, such as the thinking of a model.
    """
    messages = host.conversation.get_messages()
    history = history_tokens(host, messages[1:])
    if not history or not counted_tokens(host):
        return 1.0
    fixed = history_tokens(host, messages[:1]) + _pinned_tokens(host)
    fixed += _tool_tokens(host)
    return max(_LEAST_SCALE, (size - fixed) / history)


def _tool_tokens(host: Any) -> int:
    """About what the tool list of the last request takes."""
    schemas = getattr(host, "_sent_tools", None) or ()
    return int(sum(closer_tokens(json.dumps(one.to_api_format())) for one in schemas))


def _pinned_tokens(host: Any) -> int:
    pins = getattr(host, "pinned", None)
    return int(pins.text_length() / CHARS_PER_TOKEN) if pins is not None else 0


def mandatory_tokens(host: Any) -> int:
    """Size of what no compaction removes: system prompt, pins, newest user message."""
    messages = host.conversation.get_messages()
    kept = messages[:1]
    newest = latest_user_index(messages)
    if newest is not None:
        kept.append(messages[newest])
    size = estimate_messages_tokens(kept) + _pinned_tokens(host)
    return size + _unestimated(host, kept, tools=False)


def answer_room(host: Any) -> Room:
    """The room of ``host``'s model, with what the results of one answer may take.

    They fit behind what no compaction removes, so that the model reads them itself
    before a summary takes their place.
    """
    room = room_of(getattr(host, "llm", None))
    if not room.small:
        return room
    fixed = mandatory_tokens(host) + _unestimated(host, [], tools=True)
    return room.shared(room.request - fixed - summary_tokens(room.tokens))


def summary_tokens(window: int) -> int:
    """The most tokens of a summary; it grows with the window it has to fit."""
    return max(512, min(16_384, window // 16))


def sent_tokens(
    llm: Any, messages: list[dict[str, Any]], tools: list[ToolSchema]
) -> int:
    """About how large the request with ``messages`` and ``tools`` is.

    0 when the service of ``llm`` never told how much context the model has.
    """
    if not getattr(llm, "told_window", 0):
        return 0
    size = sum(closer_tokens(json.dumps(tool.to_api_format())) for tool in tools)
    for message in messages:
        content = message.get("content") or ""
        for part in [content] if isinstance(content, str) else content:
            words = part if isinstance(part, str) else part.get("text")
            if words is None:
                size += played_tokens([part], PLAYED) or PICTURE_TOKENS
            else:
                size += closer_tokens(words)
        if calls := message.get("tool_calls"):
            size += closer_tokens(json.dumps(calls, default=str))
    return int(size)


async def request_again(host: Any) -> list[dict[str, Any]]:
    """The request of ``host`` made anew from its present history."""
    before_send = getattr(host, "before_send", None)
    if callable(before_send):
        before_send()
        host.renew_request_tools()
    note_request(host)
    return await host.request_messages()
