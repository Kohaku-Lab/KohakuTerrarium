"""Scripted LLM provider for deterministic testing."""

import asyncio
import json
import re
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any, AsyncIterator

from kohakuterrarium.llm.base import ChatResponse, NativeToolCall
from kohakuterrarium.llm.cache_lifetime import UNSTATED
from kohakuterrarium.llm.message import Message
from kohakuterrarium.llm.media.played import PLAYED
from kohakuterrarium.llm.media.reference import (
    current_media_session_path,
    resolve_session_image_urls,
)


@dataclass
class ScriptEntry:
    """Configure one response, optional user-text match, stream timing, and the
    provider usage (``prompt_tokens`` / ``completion_tokens`` / …) the call reports.
    With ``breaks`` the connection breaks after the response. ``find`` is a pattern:
    what its group finds in the last user message takes the place of ``{found}``.
    ``calls`` are the tools the model calls: ``("name", {"argument": value})``."""

    response: str = ""
    match: str | None = None
    delay_per_chunk: float = 0
    chunk_size: int = 10
    usage: dict[str, int] | None = None
    breaks: bool = False
    find: str | None = None
    calls: Sequence[tuple[str, dict[str, Any]]] = ()


class ScriptedLLM:
    """Return deterministic scripted responses and retain every call for assertions."""

    # The tools that the last answer calls, as every provider tells them.
    last_tool_calls: Sequence[NativeToolCall] = ()
    # What the model takes beside text (see ``BaseLLMProvider``); None: pictures.
    takes: Sequence[str] | None = None
    plays = PLAYED

    def __init__(self, script: list[ScriptEntry] | list[str] | None = None):
        """Initialize from entries or strings, defaulting to one ``"OK"`` response."""
        if script is None:
            script = ["OK"]

        self.script: list[ScriptEntry] = []
        for entry in script:
            if isinstance(entry, str):
                self.script.append(ScriptEntry(response=entry))
            else:
                self.script.append(entry)

        self.call_count: int = 0
        self.call_log: list[list[dict[str, Any]]] = []
        # The names in the tool list of each call, in the order they were sent.
        self.tool_log: list[list[str]] = []
        # Set to 0 for a provider whose cache never lasts until the next request.
        self.cache_seconds: float = UNSTATED
        # The time in which a prompt is in the cache for sure; None: not known.
        self.cache_promised: float | None = None
        # Whether a message may bring tools (see ``BaseLLMProvider``).
        self.adds_tools: bool = False
        # Provider-style usage of the most recent call; empty when unscripted.
        self.last_usage: dict[str, int] = {}
        # That of calls that broke or were stopped, as ``BaseLLMProvider`` keeps it.
        self.lost_usage: tuple[dict[str, int], ...] = ()
        # Match-gated retries must advance through duplicate match entries.
        self._used_indices: set[int] = set()

    def cache_lifetime(self) -> float:
        return self.cache_seconds

    def cache_promise(self) -> float | None:
        return self.cache_promised

    def takes_added_tools(self) -> bool:
        return self.adds_tools

    def _normalize_messages(
        self,
        messages: list[Message] | list[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        """Normalize request messages and prepare session-owned images for call logs."""
        normalized = (
            messages
            if not messages or isinstance(messages[0], dict)
            else [msg.to_dict() for msg in messages]
        )
        if (session_path := current_media_session_path()) is not None:
            normalized = resolve_session_image_urls(
                normalized, session_path=session_path
            )
        return normalized

    @staticmethod
    def _last_user(messages: list[dict[str, Any]]) -> str:
        """The text of the last user message."""
        for msg in reversed(messages):
            if msg.get("role") == "user":
                content = msg.get("content", "")
                if isinstance(content, str):
                    return content
                return " ".join(
                    p.get("text", "")
                    for p in content or ()
                    if isinstance(p, dict) and p.get("type") == "text"
                )
        return ""

    def _find_entry(self, messages: list[dict[str, Any]]) -> ScriptEntry:
        """Select the next unused matching entry or sequential fallback."""
        last_user = self._last_user(messages)
        # Match-gated entries take priority and are consumed once.
        for idx, entry in enumerate(self.script):
            if (
                entry.match is not None
                and entry.match in last_user
                and idx not in self._used_indices
            ):
                self._used_indices.add(idx)
                return entry

        idx = self.call_count
        while idx < len(self.script):
            entry = self.script[idx]
            if entry.match is None:
                self._used_indices.add(idx)
                return entry
            idx += 1

        # Exhausted scripts repeat the last entry for deterministic behavior.
        return self.script[-1]

    async def chat(
        self,
        messages: list[Message] | list[dict[str, Any]],
        *,
        stream: bool = True,
        **kwargs: Any,
    ) -> AsyncIterator[str]:
        normalized = self._normalize_messages(messages)
        self.call_log.append(normalized)
        self.tool_log.append([tool.name for tool in kwargs.get("tools") or ()])
        entry = self._find_entry(normalized)
        self.call_count += 1
        self.last_usage = dict(entry.usage) if entry.usage else {}
        if any(one.calls for one in self.script):
            self.last_tool_calls = [
                NativeToolCall(f"call-{self.call_count}-{at}", name, json.dumps(args))
                for at, (name, args) in enumerate(entry.calls)
            ]

        response = entry.response
        if entry.find:
            found = re.search(entry.find, self._last_user(normalized))
            response = response.replace("{found}", found[1] if found else "")
        chunk_size = entry.chunk_size

        answered = False
        try:
            for i in range(0, len(response), chunk_size):
                chunk = response[i : i + chunk_size]
                yield chunk
                if entry.delay_per_chunk > 0:
                    await asyncio.sleep(entry.delay_per_chunk)
            if entry.breaks:
                raise ConnectionError("The connection to the scripted model broke.")
            answered = True
        finally:
            if not answered and self.last_usage:
                self.lost_usage = (*self.lost_usage, self.last_usage)
                self.last_usage = {}

    def reload_credentials(self) -> bool:
        """It has no key: nothing changes."""
        return False

    async def close(self) -> None:
        """Satisfy the production provider lifecycle contract."""
        return None

    async def chat_complete(
        self,
        messages: list[Message] | list[dict[str, Any]],
        **kwargs: Any,
    ) -> ChatResponse:
        """Collect the scripted stream into a complete chat response."""
        parts: list[str] = []
        async for chunk in self.chat(messages, stream=False, **kwargs):
            parts.append(chunk)
        content = "".join(parts)
        return ChatResponse(
            content=content,
            finish_reason="stop",
            usage={
                "prompt_tokens": 0,
                "completion_tokens": 0,
                "total_tokens": 0,
                **self.last_usage,
            },
            model="scripted-test",
        )

    @property
    def last_messages(self) -> list[dict[str, Any]] | None:
        """Return the most recent normalized request messages."""
        return self.call_log[-1] if self.call_log else None

    @property
    def last_user_message(self) -> str:
        """Return the latest logged user-message content as text."""
        if not self.call_log:
            return ""
        for msg in reversed(self.call_log[-1]):
            if msg.get("role") == "user":
                content = msg.get("content", "")
                return content if isinstance(content, str) else str(content)
        return ""
