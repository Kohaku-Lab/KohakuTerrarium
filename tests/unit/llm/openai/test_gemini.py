"""Gemini behind its OpenAI-compatible address: what it needs that others refuse."""

import pytest

from kohakuterrarium.bootstrap.llm import _create_from_profile
from kohakuterrarium.llm.openai.helpers import TOOL_CALL_EXTRA_KEY
from kohakuterrarium.llm.openai.provider import OpenAIProvider
from kohakuterrarium.llm.presets import catalog as presets_mod
from kohakuterrarium.llm.profiles.resolve import get_profile, save_backend, save_profile
from kohakuterrarium.llm.profiles.types import LLMBackend, LLMPreset
from tests.helpers.models.chat_answers import attach_transport, replying

pytestmark = pytest.mark.real_llm_provider

GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/openai/"
SIGNATURE = {"google": {"thought_signature": "opaque-signature"}}
IMAGE = {"type": "image_url", "image_url": {"url": "data:image/png;base64,AAAA"}}
DONE = {"content": "done", "finish_reason": "stop"}
ASK = {"role": "user", "content": "echo"}


@pytest.fixture(autouse=True)
def gemini_key(monkeypatch, tmp_path):
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path))
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.setattr(presets_mod, "list_packages", lambda: [])
    presets_mod._all_presets_cache = None
    presets_mod._all_presets_key = None
    yield
    presets_mod._all_presets_cache = None
    presets_mod._all_presets_key = None


def call(name):
    function = {"name": "echo", "arguments": "{}"}
    return {"id": name, "type": "function", "function": function}


async def sent_by(provider, messages):
    """The body that ``provider`` sends for ``messages``."""
    bodies = []
    await attach_transport(provider, replying([DONE], bodies))
    assert (await provider.chat_complete(messages)).content == "done"
    await provider.close()
    return bodies[0]


@pytest.mark.parametrize(
    "selector,level",
    [
        ("gemini/gemini-helium", "HIGH"),
        ("gemini/gemini-4-carbon@thinking=low", "LOW"),
        ("gemini/gemini-3.8-flash@thinking=medium", "MEDIUM"),
        ("gemini/gemini-3.5-flash-lite", "MEDIUM"),
        ("gemini/gemini-3.5-flash-lite@thinking=minimal", "MINIMAL"),
    ],
)
async def test_thinking_level_is_nested_under_body_extra_body(selector, level):
    body = await sent_by(_create_from_profile(get_profile(selector)), [ASK])
    assert "google" not in body
    assert body["extra_body"] == {
        "google": {"thinking_config": {"thinking_level": level}}
    }


@pytest.mark.parametrize("streaming", [False, True])
@pytest.mark.parametrize(
    "selector,gemini",
    [
        ("gemini/gemini-4-carbon", True),
        ("gateway/google", True),
        ("gateway/other", False),
    ],
)
async def test_the_signature_of_a_call_goes_back_to_gemini(streaming, selector, gemini):
    url, key = "https://gateway.example/v1", "GEMINI_API_KEY"
    save_backend(LLMBackend("gateway", "openai", url, key, api_dialect="generic"))
    for name, dialect in [("google", "gemini"), ("other", None)]:
        save_profile(LLMPreset(name, "gemini-4-argon", "gateway", api_dialect=dialect))
    signed = {"index": 0, **call("call-1"), "extra_content": SIGNATURE}
    bodies = []
    provider = _create_from_profile(get_profile(selector))
    provider.prompt_cache_key = "session"
    replies = [{"tool_calls": [signed], "finish_reason": "tool_calls"}, DONE]
    await attach_transport(provider, replying(replies, bodies))
    assert [part async for part in provider.chat([ASK], stream=streaming) if part] == []
    state = provider.last_assistant_extra_fields
    assert state[TOOL_CALL_EXTRA_KEY] == {"call-1": SIGNATURE}
    history = [
        ASK,
        {"role": "assistant", "content": "", "tool_calls": [call("call-1")], **state},
        {"role": "tool", "tool_call_id": "call-1", "content": [IMAGE]},
    ]
    await provider.chat_complete(history)
    assert TOOL_CALL_EXTRA_KEY not in provider.last_assistant_extra_fields
    await provider.close()
    answered = bodies[1]["messages"][1]
    assert TOOL_CALL_EXTRA_KEY not in answered
    assert answered["tool_calls"][0].get("extra_content") == (
        SIGNATURE if gemini else None
    )
    assert [("prompt_cache_key" in body) for body in bodies] == [not gemini] * 2


async def test_a_signature_of_gemini_is_not_sent_to_another_endpoint():
    provider = OpenAIProvider(
        api_key="k", base_url="https://openrouter.ai/api/v1", model="google/gemini"
    )
    answered = {"role": "assistant", "content": "", "tool_calls": [call("call-1")]}
    result = {"role": "tool", "tool_call_id": "call-1", "content": "ok"}
    held = {**answered, TOOL_CALL_EXTRA_KEY: {"call-1": SIGNATURE}}
    body = await sent_by(provider, [ASK, held, result])
    assert body["messages"] == [ASK, answered, result]


def tool(name, content):
    return {"role": "tool", "tool_call_id": name, "content": content}


@pytest.mark.parametrize(
    ("base_url", "dialect", "moved"),
    [
        (GEMINI_URL, None, True),
        (GEMINI_URL, "generic", False),
        ("https://compatible.example/v1", None, False),
    ],
)
@pytest.mark.parametrize("last", [True, False])
async def test_images_of_tools_follow_the_round_on_gemini(
    base_url, dialect, moved, last
):
    calls = [call("call-1"), call("call-2")]
    after = [] if last else [{"role": "user", "content": [IMAGE]}]
    history = [
        ASK,
        {"role": "assistant", "content": "", "tool_calls": calls},
        tool("call-1", [{"type": "text", "text": "shot.png"}, IMAGE]),
        tool("call-2", "plain"),
        *after,
    ]
    provider = OpenAIProvider(
        api_key="k", model="m", base_url=base_url, api_dialect=dialect
    )
    sent = (await sent_by(provider, history))["messages"]
    if not moved:
        assert sent == history
        return
    assert sent[:2] == history[:2]
    assert sent[2]["tool_call_id"] == "call-1"
    assert sent[2]["content"].startswith("shot.png\n") and "image" in sent[2]["content"]
    assert sent[3] == history[3]
    assert sent[4]["role"] == "user"
    assert "call-1" in sent[4]["content"][0]["text"]
    assert sent[4]["content"][1:] == [IMAGE]
    assert sent[5:] == after
    assert history[2]["content"][1] == IMAGE
