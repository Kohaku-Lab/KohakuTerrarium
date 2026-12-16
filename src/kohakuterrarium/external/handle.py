"""Model identity an external creature exposes as ``agent.llm``.

Status displays, session info and model pickers read ``agent.llm`` for the
model name, context size and canonical identifier. The harness owns the real
model, so every request-shaped method refuses with a typed error.
"""

from typing import Any, AsyncIterator

from kohakuterrarium.errors import ExternalBackendBindingError
from kohakuterrarium.llm.base import ChatResponse, NativeToolCall
from kohakuterrarium.llm.message import Message
from kohakuterrarium.llm.profiles.resolve import LLMProfile, profile_to_identifier
from kohakuterrarium.llm.profiles.types import ModelIdentity

DEFAULT_MAX_CONTEXT = 256000


class ExternalModelHandle:
    """Identity-only stand-in for the provider of an external creature."""

    provider_native_tools: frozenset[str] = frozenset()

    def __init__(self, profile: LLMProfile | None, creature_name: str = "") -> None:
        self.profile = profile
        self._model_identity = (
            ModelIdentity.from_profile(profile)
            if profile is not None
            else ModelIdentity()
        )
        self.creature_name = creature_name
        self.model = profile.model if profile is not None else ""
        self.provider_name = (
            (profile.backend_provider_name or profile.backend_type)
            if profile is not None
            else ""
        )
        self.backend_type = profile.backend_type if profile is not None else ""
        self._llm_identifier = (
            profile_to_identifier(profile) if profile is not None else ""
        )
        self._profile_max_context = (
            profile.max_context if profile is not None else DEFAULT_MAX_CONTEXT
        )
        self._profile_context_window = (
            profile.context_window if profile is not None else None
        )
        self._last_tool_calls: list[NativeToolCall] = []
        self.last_assistant_extra_fields: dict[str, Any] = {}

    @property
    def last_tool_calls(self) -> list[NativeToolCall]:
        return self._last_tool_calls

    def _refuse(self, what: str) -> ExternalBackendBindingError:
        name = self.creature_name or "this creature"
        return ExternalBackendBindingError(
            f"{what} needs a model, but {name!r} is driven by an external harness "
            f"({self._llm_identifier or 'no model selected'}), which owns its "
            "model. Configure a model of its own for that task."
        )

    async def chat(
        self,
        messages: list[Message] | list[dict[str, Any]],
        *,
        stream: bool = True,
        tools: Any = None,
        **kwargs: Any,
    ) -> AsyncIterator[str]:
        raise self._refuse("A model request")
        yield ""  # pragma: no cover

    async def chat_complete(
        self, messages: list[Message] | list[dict[str, Any]], **kwargs: Any
    ) -> ChatResponse:
        raise self._refuse("A model request")

    def fork(self) -> "ExternalModelHandle":
        raise self._refuse("A sub-agent that inherits its parent's model")

    def with_model(self, name: str) -> "ExternalModelHandle":
        raise self._refuse(f"A sub-agent model override {name!r}")

    async def close(self) -> None:
        return None
