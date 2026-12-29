"""Integration test for the change to the next key with each kind of provider.

Each speaks another format through another client; the service is one of the test.
"""

import asyncio
import threading

import pytest

from kohakuterrarium.llm.base import fork_llm
from kohakuterrarium.llm.create import create_llm_from_profile_name
from kohakuterrarium.llm.keys import editing
from kohakuterrarium.llm.keys.states import state_of
from kohakuterrarium.llm.profiles.api_keys import local_key_list, save_api_key
from kohakuterrarium.llm.profiles.resolve import save_backend, save_profile
from kohakuterrarium.llm.profiles.types import LLMBackend, LLMPreset
from tests.helpers.models.fake_model_server import Answer, fake_model_server
from tests.helpers.waiting import wait_until

pytestmark = pytest.mark.real_llm_provider

ASK = [{"role": "user", "content": "Hello"}]
SPENT = Answer(status=429, error={"message": "No.", "code": "insufficient_quota"})


async def _said(llm) -> str:
    return "".join([piece async for piece in llm.chat(ASK)])


@pytest.mark.parametrize("kind", ["openai", "anthropic", "codex"])
async def test_the_next_key_answers_the_same_request(kind):
    with fake_model_server() as service:
        base = service.base_url
        base = base.removesuffix("/v1") if kind == "anthropic" else base
        save_backend(LLMBackend(name="acme", backend_type=kind, base_url=base))
        save_profile(LLMPreset("think", "m", "acme"))
        save_api_key("acme", "key-one")
        editing.add("acme", "key-two", "Two")
        llm = create_llm_from_profile_name("acme/think")
        beside, told = fork_llm(llm), []
        llm.on_key_change(told.append)
        try:
            assert await _said(llm) == "ok"
            service.refuses["key-one"] = SPENT
            assert await _said(llm) == "ok"
            if kind == "openai":
                # The service of the test answers in one piece only in this format.
                assert (await llm.chat_complete(ASK)).content == "ok"
            # A fork, as a sub-agent has it, takes the same key; the client of the first
            # one is not shut under it.
            assert await _said(beside) == "ok"
        finally:
            await beside.close()
            await llm.close()
        whole = kind == "openai"
        assert service.keys_asked == ["key-one"] * 2 + ["key-two"] * (2 + whole)
        assert [(one["key"], one["passed"][0]["why"]) for one in told] == [
            ("Two", "spent")
        ]


async def test_a_key_taken_meanwhile_is_not_blamed_for_the_one_before():
    """The user puts another key first while the service still refuses the old one."""
    with fake_model_server() as service:
        save_backend(
            LLMBackend(name="acme", backend_type="openai", base_url=service.base_url)
        )
        save_profile(LLMPreset("think", "m", "acme"))
        save_api_key("acme", "key-one")
        second = editing.add("acme", "key-two", "Two")
        llm = create_llm_from_profile_name("acme/think")
        now = threading.Event()
        service.refuses["key-one"] = Answer(
            status=401, error={"message": "No"}, after=now
        )
        asked = asyncio.create_task(_said(llm))
        await wait_until(lambda: service.keys_asked, what="the request")
        editing.put_in_order("acme", [second])
        assert await asyncio.to_thread(llm.reload_credentials)
        now.set()
        try:
            assert await asked == "ok"
        finally:
            await llm.close()
        assert service.keys_asked == ["key-one", "key-two"]
        known = {key.name: state_of("acme", key) for key in local_key_list("acme").keys}
        assert known["Two"] is None
        assert known[""].kind == "wrong"
