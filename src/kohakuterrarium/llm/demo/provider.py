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
    """Plays the reply that belongs to the last message of the conversation.

    The conversation alone decides which one, so a resumed session goes on
    where it was. Anything outside the script gets one fixed line.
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
        asked = next(
            (i for i in range(len(messages) - 1, -1, -1) if _asks(messages[i])), None
        )
        said = messages[asked]["content"] if asked is not None else ""
        replies = next(
            (part.replies for part in self._script.parts if part.answers in said), None
        )
        if replies is None:
            return Reply(self._script.free)
        since = messages[asked + 1 :]
        done = sum(message["role"] == "assistant" for message in since)
        reply = replies[min(done, len(replies) - 1)]
        results = [m["content"] for m in since if m["role"] == "tool"]
        if reply.refused and results and _REFUSED in results[-1]:
            return Reply(reply.refused)
        return reply


def _asks(message: dict[str, str]) -> bool:
    return message["role"] == "user"


def _plain(message: Message | dict[str, Any]) -> dict[str, str]:
    data = message if isinstance(message, dict) else message.to_dict()
    content = data.get("content") or ""
    if not isinstance(content, str):
        parts = (part for part in content if isinstance(part, dict))
        content = "\n".join(str(part.get("text") or "") for part in parts)
    return {"role": str(data.get("role")), "content": content}


__all__ = ["DemoProvider"]
