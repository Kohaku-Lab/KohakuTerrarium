"""Deterministic response streams for incomplete-turn integration tests."""

from kohakuterrarium.errors import ResponseStreamError
from kohakuterrarium.testing.llm import ScriptedLLM


class InterruptedResponseLLM(ScriptedLLM):
    """Deliver one response, then raise ``error`` (an unconfirmed stream outcome)."""

    error: Exception | None = None

    async def chat(self, messages, **kwargs):
        async for chunk in super().chat(messages, **kwargs):
            yield chunk
        if self.last_user_message == "incomplete response":
            raise self.error or ResponseStreamError()
