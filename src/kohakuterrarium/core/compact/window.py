"""Measure the next model request and recover one the provider refused for length."""

import asyncio
from typing import Any, NamedTuple

from kohakuterrarium.core.compact.splice import latest_user_index
from kohakuterrarium.core.conversation.elide import (
    CHARS_PER_TOKEN,
    estimate_messages_tokens,
)


class PromptMeasure(NamedTuple):
    """A provider-reported prompt size and the messages that bound its prompt."""

    head: Any
    reply: Any
    prompt_tokens: int


def context_head(conversation: Any) -> Any:
    """The first message after the system prompt; every rewrite of history replaces it."""
    messages = conversation.get_messages()
    return messages[1] if len(messages) > 1 else None


def record_prompt_usage(host: Any, head: Any, reply: Any, usage: dict | None) -> None:
    """Keep the size a provider reported for the request that ``reply`` answered."""
    tokens = int((usage or {}).get("prompt_tokens") or 0)
    if tokens > 0 and reply is not None:
        host._measured_prompt = PromptMeasure(head, reply, tokens)


def request_tokens(host: Any) -> int:
    """Size of ``host``'s next request: the last measured prompt plus what followed it.

    Without a measurement of the current history the whole of it is estimated.
    """
    messages = host.conversation.get_messages()
    measured = getattr(host, "_measured_prompt", None)
    if measured is not None and context_head(host.conversation) is measured.head:
        for index in range(len(messages) - 1, 0, -1):
            if messages[index] is measured.reply:
                return measured.prompt_tokens + estimate_messages_tokens(
                    messages[index:]
                )
    return estimate_messages_tokens(messages) + _pinned_tokens(host)


def unreported_tokens(host: Any) -> int:
    """Size of ``host``'s next request when its service never counts tokens, else 0."""
    if host is None or getattr(host, "_measured_prompt", None) is not None:
        return 0
    return request_tokens(host)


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
    return estimate_messages_tokens(kept) + _pinned_tokens(host)


async def rescue_overflow(manager: Any, host: Any) -> list[dict[str, Any]] | None:
    """Compact, joining a running round, and return the request to retry with."""
    told = getattr(getattr(host, "llm", None), "told_window", 0)
    if 0 < told < manager.config.max_tokens:
        manager.config.max_tokens = told
    # An overflowing request carries no usage, so usage-driven auto-compact
    # never starts; the rescue itself must.
    if not manager.is_compacting:
        # Like auto-compact, the rescue honours compact.enabled=false.
        if not manager.config.enabled or not manager.trigger_compact():
            return None
    # An overflow inside the summarization call reaches this hook from the
    # compact task itself, which must not wait for its own completion.
    if getattr(manager, "_compact_task", None) is asyncio.current_task():
        return None
    await manager.wait_for_current()
    if host is None:
        return None
    before_send = getattr(host, "before_send", None)
    if callable(before_send):
        before_send()
        host.renew_request_tools()
    messages = host.conversation.to_messages(
        slips=True, known_names=host.registry.known_names()
    )
    pins = getattr(host, "pinned", None)
    return pins.apply(messages) if pins is not None else messages
