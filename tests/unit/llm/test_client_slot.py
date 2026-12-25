"""``llm/client_slot.py``: the SDK client is made once, late, and off the event loop."""

import asyncio
import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

import httpx
import pytest

from kohakuterrarium.llm.client_slot import ClientSlot, prepare_in_background
from kohakuterrarium.llm.openai.provider import OpenAIProvider
from tests.helpers.models.anthropic_stream import anthropic_provider
from tests.helpers.models.chat_answers import answer

pytestmark = pytest.mark.real_llm_provider

ROOT = Path(__file__).resolve().parents[3]
BUILDS_WITHOUT_SDK = """
import sys
from kohakuterrarium.llm.anthropic.provider import AnthropicProvider
from kohakuterrarium.llm.openai.provider import OpenAIProvider
for provider in (OpenAIProvider, AnthropicProvider):
    made = provider(api_key="test", model="test", base_url="http://127.0.0.1:9/v1")
    made.with_model("other").fork()
print([name for name in ("openai", "anthropic", "httpx") if name in sys.modules])
"""


class _Client:
    def __init__(self):
        self.closed = False

    def is_closed(self):
        return self.closed

    async def close(self):
        self.closed = True


def _provider(made):
    """A provider whose client answers "ok"; ``made`` gets the thread of each build."""
    provider = OpenAIProvider(api_key="old", model="test")
    build = provider._new_client

    def record():
        made.append(threading.get_ident())
        return build().with_options(
            http_client=httpx.AsyncClient(
                transport=httpx.MockTransport(
                    lambda request: answer(
                        json.loads(request.content).get("stream", False), content="ok"
                    )
                )
            )
        )

    provider._new_client = record
    provider._client_slot = ClientSlot(record)
    return provider


async def _says(provider, stream=True):
    messages = [{"role": "user", "content": "hi"}]
    return "".join([part async for part in provider.chat(messages, stream=stream)])


def test_many_threads_get_one_client():
    made = []

    def build():
        time.sleep(0.02)
        made.append(_Client())
        return made[-1]

    slot, got = ClientSlot(build), []
    threads = [
        threading.Thread(target=lambda: got.append(slot.get())) for _ in range(8)
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert len(made) == 1
    assert got == made * 8


async def test_a_client_that_was_never_made_is_not_made_by_closing():
    slot = ClientSlot(lambda: pytest.fail("made to be closed"))
    assert not slot.is_closed()
    await slot.close()
    assert slot.is_closed()


def test_a_provider_and_its_siblings_do_without_the_sdk():
    environment = {**os.environ, "PYTHONPATH": str(ROOT / "src")}
    environment.pop("KT_TEST_LLM_SCRIPT", None)
    said = subprocess.run(
        [sys.executable, "-c", BUILDS_WITHOUT_SDK],
        cwd=ROOT,
        env=environment,
        capture_output=True,
        text=True,
        check=True,
    )
    assert said.stdout.strip() == "[]"


@pytest.mark.parametrize("stream", [True, False])
async def test_the_first_request_makes_the_client_in_another_thread(stream):
    made = []
    provider = _provider(made)
    assert await _says(provider, stream) == "ok"
    assert await _says(provider, stream) == "ok"
    assert len(made) == 1
    assert made[0] != threading.get_ident()
    await provider.close()


async def test_a_fork_shares_the_client_whoever_needs_it_first():
    made = []
    provider = _provider(made)
    fork = provider.fork()
    assert await _says(fork) == "ok"
    assert fork._client is provider._client
    await fork.close()
    assert await _says(provider) == "ok"
    assert len(made) == 1
    await provider.close()


async def test_a_fork_works_on_after_its_owner_closed_without_a_client():
    made = []
    provider = _provider(made)
    fork = provider.fork()
    await provider.close()
    assert await _says(fork) == "ok"
    client = fork._client
    await fork.close()
    assert client.is_closed()


async def test_a_new_key_before_the_first_request_is_the_one_used(monkeypatch):
    monkeypatch.setattr(
        "kohakuterrarium.llm.openai.provider.get_api_key", lambda name: "new"
    )
    made = []
    provider = _provider(made)
    provider.provider_name = "openai"
    assert provider.reload_credentials() is True
    assert made == []
    assert await _says(provider) == "ok"
    assert provider._client.api_key == "new"
    await provider.close()


async def test_no_retries_is_kept_by_a_client_made_later():
    provider = anthropic_provider("claude-sonnet-4-6")
    provider._client_slot = ClientSlot(provider._new_client)
    provider.stop_retrying()
    assert provider._client.max_retries == 0
    await provider.close()


async def _until(true):
    async with asyncio.timeout(10):
        while not true():
            await asyncio.sleep(0.01)


async def test_prepared_in_the_background_the_client_waits_for_the_request():
    made = []
    provider = _provider(made)
    prepare_in_background(provider)
    await _until(lambda: provider.client_prepared)
    prepare_in_background(provider)
    assert await _says(provider) == "ok"
    assert len(made) == 1
    await provider.close()


async def test_a_client_that_cannot_be_prepared_fails_at_the_request():
    provider = _provider([])
    asked = []

    def broken():
        asked.append(True)
        raise RuntimeError("no such endpoint")

    provider._new_client = broken
    provider._client_slot = ClientSlot(broken)
    prepare_in_background(provider)
    await _until(lambda: asked)
    with pytest.raises(RuntimeError, match="no such endpoint"):
        await _says(provider)
