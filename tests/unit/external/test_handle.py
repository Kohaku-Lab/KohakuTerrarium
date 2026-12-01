"""``external/handle.py``: the identity-only ``agent.llm`` of an external creature."""

import pytest

from kohakuterrarium.errors import ExternalBackendBindingError, LLMNotConfiguredError
from kohakuterrarium.external.handle import DEFAULT_MAX_CONTEXT, ExternalModelHandle
from kohakuterrarium.llm.base import fork_llm
from kohakuterrarium.llm.profiles.types import LLMProfile


def _profile() -> LLMProfile:
    profile = LLMProfile(
        name="h-1",
        model="m1",
        provider="fakeh",
        backend_type="fakeh",
        max_context=1234,
    )
    profile.context_window = 4321
    return profile


class TestIdentity:
    def test_carries_profile_identity(self):
        handle = ExternalModelHandle(_profile(), "bot")
        assert handle.model == "m1"
        assert handle.backend_type == "fakeh"
        assert handle.provider_name == "fakeh"
        assert handle._llm_identifier == "fakeh/h-1"
        assert handle._profile_max_context == 1234
        assert handle._profile_context_window == 4321
        assert handle.provider_native_tools == frozenset()

    def test_no_profile_is_an_empty_identity(self):
        handle = ExternalModelHandle(None)
        assert handle.model == "" and handle._llm_identifier == ""
        assert handle._profile_max_context == DEFAULT_MAX_CONTEXT


class TestNeverAModel:
    async def test_chat_refuses(self):
        handle = ExternalModelHandle(_profile(), "bot")
        with pytest.raises(ExternalBackendBindingError, match="'bot'"):
            async for _ in handle.chat([{"role": "user", "content": "x"}]):
                pass

    async def test_chat_complete_refuses_with_a_value_error_family(self):
        handle = ExternalModelHandle(_profile(), "bot")
        with pytest.raises(LLMNotConfiguredError):
            await handle.chat_complete([])

    def test_a_sub_agent_cannot_inherit_it(self):
        handle = ExternalModelHandle(_profile(), "bot")
        with pytest.raises(ExternalBackendBindingError, match="inherits"):
            fork_llm(handle)
        with pytest.raises(ExternalBackendBindingError, match="override"):
            handle.with_model("other")

    async def test_close_is_harmless(self):
        assert await ExternalModelHandle(None).close() is None
