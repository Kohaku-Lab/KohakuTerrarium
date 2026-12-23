"""Answers from the tutorial's script. Nothing leaves this computer."""

import asyncio
import json
from collections.abc import AsyncIterator
from typing import Any
from uuid import uuid4

from kohakuterrarium.llm.base import (
    BaseLLMProvider,
    ChatResponse,
    LLMConfig,
    NativeToolCall,
    ToolSchema,
)
from kohakuterrarium.llm.demo.script import Reply, script
from kohakuterrarium.llm.message import Message

_CHUNK = 6
_REFUSED = "permgate:"
_NO_USAGE = {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}


class DemoProvider(BaseLLMProvider):
    """Plays the replies that belong to what the conversation asked last.

    The conversation alone decides which, so a resumed session goes on where it
    was. What arrived together is answered together; anything outside the script
    gets one fixed line.
    """

    provider_name = "demo"
    chunk_seconds = 0.02

    def __init__(self, lang: str) -> None:
        super().__init__(LLMConfig(model="demo"))
        self.model = "demo"
        self.script_language = lang
        self._script = script(lang)

    async def chat(
        self,
        messages: list[Message] | list[dict[str, Any]],
        *,
        stream: bool = True,
        tools: list[ToolSchema] | None = None,
        **kwargs: Any,
    ) -> AsyncIterator[str]:
        reply = self._reply([_plain(message) for message in messages])
        self._last_tool_calls = [
            NativeToolCall(
                id=f"demo_{uuid4().hex[:12]}",
                name=call.tool,
                arguments=json.dumps(call.args, ensure_ascii=False),
            )
            for call in reply.calls
        ]
        for start in range(0, len(reply.text), _CHUNK):
            yield reply.text[start : start + _CHUNK]
            await asyncio.sleep(self.chunk_seconds)

    async def chat_complete(
        self, messages: list[Message] | list[dict[str, Any]], **kwargs: Any
    ) -> ChatResponse:
        text = self._reply([_plain(message) for message in messages]).text
        return ChatResponse(text, "stop", dict(_NO_USAGE), self.model)

    def _reply(self, messages: list[dict[str, str]]) -> Reply:
        said, since = _asked(messages)
        parts = [part for part in self._script.parts if part.answers in said]
        if not parts:
            return Reply(self._script.free)
        parts.sort(key=lambda part: said.index(part.answers))
        done = sum(message["role"] == "assistant" for message in since)
        turn = min(done, max(len(part.replies) for part in parts) - 1)
        replies = [part.replies[turn] for part in parts if turn < len(part.replies)]
        refused = any(_REFUSED in m["content"] for m in since if m["role"] == "tool")
        texts = [r.refused if refused and r.refused else r.text for r in replies]
        return Reply(
            "\n\n".join(text for text in texts if text),
            tuple(call for reply in replies for call in reply.calls),
        )


def _asked(messages: list[dict[str, str]]) -> tuple[str, list[dict[str, str]]]:
    """The user messages at the end that nothing separates, as one text, and what
    came after them."""
    end = len(messages)
    while end and messages[end - 1]["role"] != "user":
        end -= 1
    start = end
    while start and messages[start - 1]["role"] == "user":
        start -= 1
    said = "\n".join(message["content"] for message in messages[start:end])
    return said, messages[end:]


def _plain(message: Message | dict[str, Any]) -> dict[str, str]:
    data = message if isinstance(message, dict) else message.to_dict()
    content = data.get("content") or ""
    if not isinstance(content, str):
        parts = (part for part in content if isinstance(part, dict))
        content = "\n".join(str(part.get("text") or "") for part in parts)
    return {"role": str(data.get("role")), "content": content}


__all__ = ["DemoProvider"]
