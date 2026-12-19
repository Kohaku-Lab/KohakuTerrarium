"""A scripted LLM whose replies a test streams piece by piece."""

import asyncio

from kohakuterrarium.testing.llm import ScriptedLLM


class FedLLM(ScriptedLLM):
    """Answer ``<request>``, or stream the pieces put in a matching feed until ``None``.

    Feeds and ``replies`` are keyed by a text the request contains, and serve
    one call each. Reported usage grows with every call, so turns can be told
    apart by it.
    """

    def __init__(self) -> None:
        super().__init__()
        self.replies: dict[str, str] = {}
        self._feeds: dict[str, asyncio.Queue] = {}

    def feed(self, text: str) -> asyncio.Queue:
        """Hold the next answer to a request containing ``text``; stream from here."""
        return self._feeds.setdefault(text, asyncio.Queue())

    @property
    def requests(self) -> list[str]:
        """The last user message of every call, oldest first."""
        return [
            [m["content"] for m in call if m["role"] == "user"][-1]
            for call in self.call_log
        ]

    async def chat(self, messages, **kwargs):
        self.call_log.append(self._normalize_messages(messages))
        calls = len(self.call_log)
        self.last_usage = {
            "prompt_tokens": calls,
            "completion_tokens": calls,
            "total_tokens": 2 * calls,
        }
        request = self.requests[-1]
        feed = _take(self._feeds, request)
        if feed is None:
            yield _take(self.replies, request) or f"<{request}>"
            return
        while (piece := await feed.get()) is not None:
            yield piece


def _take(answers: dict, request: str):
    key = next((key for key in answers if key in request), None)
    return answers.pop(key, None)
