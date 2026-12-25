"""A scripted model whose provider caches prompts, by the clock of the test."""

import json
from typing import Any

from kohakuterrarium.testing.clock import FakeClock
from kohakuterrarium.testing.llm import ScriptedLLM, ScriptEntry

SUMMARY = "### Current Goal\nShip it.\n### Progress\n[DONE] all\n### Key Facts\nK12179"


def tokens_of(value: Any) -> int:
    return len(json.dumps(value, default=str)) // 4


class CachingLLM(ScriptedLLM):
    """Reads what a request shares with the one before from its cache, writes the rest."""

    model = "claude-opus-5-6"

    def __init__(self, clock: FakeClock, script: list[ScriptEntry], lasts: float = 300):
        super().__init__(script)
        self.clock = clock
        self.lasts = self.cache_promised = lasts
        self._cached: tuple[float, list, list] = (0.0, [], [])

    async def chat(self, messages, *, stream=True, **kwargs):
        messages, now = self._normalize_messages(messages), self.clock.now()
        tools = [tool.to_api_format() for tool in kwargs.get("tools") or ()]
        until, before, with_tools = self._cached
        read = tokens_of(tools) if now < until and tools == with_tools else 0
        for old, new in zip(before, messages) if read else ():
            if old != new:
                break
            read += tokens_of(new)
        prompt = tokens_of(tools) + sum(map(tokens_of, messages))
        self._cached = (now + self.lasts, messages, tools)
        said = 0
        async for chunk in super().chat(messages, stream=stream, **kwargs):
            said += len(chunk)
            yield chunk
        self.last_usage = {
            "prompt_tokens": prompt,
            "completion_tokens": said // 4,
            "cached_tokens": read,
            "cache_write_tokens": prompt - read,
        }
