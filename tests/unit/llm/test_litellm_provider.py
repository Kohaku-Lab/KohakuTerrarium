"""Unit tests for ``llm/litellm_provider.py`` reasoning-field capture.

LiteLLM is an optional dependency, so the SDK module is replaced with a small
fake that exposes the same ``acompletion`` surface used by the provider.
"""

import base64
import importlib
import sys
import threading
from pathlib import Path
from types import SimpleNamespace

import pytest

from kohakuterrarium.errors import UnusableResponseError
from kohakuterrarium.llm.media.reference import session_media_scope

# The first test in a worker imports litellm, which is slow under parallel load.
pytestmark = [pytest.mark.real_llm_provider, pytest.mark.timeout(240)]


class _FakeLitellm:
    acompletion = None


class _ModelExtra:
    def __init__(self, model_extra=None, model_fields_set=None, **attrs):
        self.model_extra = model_extra
        self.model_fields_set = model_fields_set
        self.__dict__.update(attrs)


class _Delta(_ModelExtra):
    def __init__(self, content=None, tool_calls=None, **kwargs):
        super().__init__(**kwargs)
        self.content = content
        self.tool_calls = tool_calls


class _Choice:
    def __init__(self, delta):
        self.delta = delta


class _Chunk:
    def __init__(self, delta):
        self.choices = [_Choice(delta)]


class _Message(_ModelExtra):
    def __init__(self, content, **kwargs):
        super().__init__(**kwargs)
        self.content = content
        self.tool_calls = None


class _Usage:
    prompt_tokens = 10
    completion_tokens = 5
    total_tokens = 15


class _Response:
    def __init__(self, message):
        self.choices = [
            type("Choice", (), {"message": message, "finish_reason": "stop"})()
        ]
        self.usage = _Usage()
        self.model = "fake"


_fake_litellm = _FakeLitellm()


PROVIDER_MODULE = "kohakuterrarium.llm.litellm_provider"


@pytest.fixture
def lpm(monkeypatch):
    """Import the provider afresh against the fake SDK, then restore what was there.

    A provider module imported earlier in the same worker is bound to the real
    SDK, which would then run instead of the fake.
    """
    parent = importlib.import_module("kohakuterrarium.llm")
    previous = sys.modules.pop(PROVIDER_MODULE, None)
    previous_attribute = parent.__dict__.get("litellm_provider")
    monkeypatch.setitem(sys.modules, "litellm", _fake_litellm)
    module = importlib.import_module(PROVIDER_MODULE)
    yield module, _fake_litellm
    sys.modules.pop(PROVIDER_MODULE, None)
    parent.__dict__.pop("litellm_provider", None)
    if previous is not None:
        sys.modules[PROVIDER_MODULE] = previous
        parent.__dict__["litellm_provider"] = previous_attribute


class TestMediaReferences:
    @pytest.mark.parametrize("stream", [False, True])
    async def test_selected_image_reads_run_off_loop_with_session_context(
        self, lpm, monkeypatch, tmp_path, stream
    ):
        module, sdk = lpm
        session = tmp_path / "own.kohakutr"
        artifacts = session.with_suffix(".artifacts")
        artifacts.mkdir()
        (artifacts / "pic.png").write_bytes(b"PNG")
        loop_thread = threading.get_ident()
        original_read = Path.read_bytes
        reads = []

        def read(path):
            reads.append(threading.get_ident())
            assert threading.get_ident() != loop_thread
            return original_read(path)

        async def reply(**params):
            assert (
                params["messages"][0]["content"][0]["image_url"]["url"]
                == "data:image/png;base64,UE5H"
            )
            if not stream:
                return _Response(_Message("ok"))

            async def chunks():
                yield _Chunk(_Delta("ok"))

            return chunks()

        monkeypatch.setattr(Path, "read_bytes", read)
        monkeypatch.setattr(sdk, "acompletion", reply)
        provider = module.LiteLLMProvider(model="openai/test", api_key="k")
        with session_media_scope(session):
            messages = [
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "image_url",
                            "image_url": {"url": "/api/sessions/own/artifacts/pic.png"},
                        }
                    ],
                }
            ]
            if stream:
                assert (
                    "".join([chunk async for chunk in provider.chat(messages)]) == "ok"
                )
            else:
                assert (await provider.chat_complete(messages)).content == "ok"
        assert len(reads) == 1

    def test_build_params_inlines_local_media_references(self, lpm, tmp_path):
        module, _ = lpm
        pic = tmp_path / "seen.png"
        pic.write_bytes(b"PNGDATA")
        provider = module.LiteLLMProvider(model="openai/gpt-4o", api_key="k")

        params = provider._build_params(
            [
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": "look"},
                        {
                            "type": "image_url",
                            "image_url": {"url": pic.resolve().as_uri()},
                        },
                    ],
                }
            ]
        )

        image = params["messages"][0]["content"][1]["image_url"]["url"]
        assert image == "data:image/png;base64," + base64.b64encode(b"PNGDATA").decode()


class TestStreamingReasoningCapture:
    async def test_reasoning_fields_packed(self, lpm, monkeypatch):
        module, fake = lpm

        async def _stream():
            yield _Chunk(
                _Delta(
                    model_extra={"reasoning_content": "think "},
                    model_fields_set={"reasoning_content"},
                )
            )
            yield _Chunk(
                _Delta(
                    content="answer",
                    model_extra={"reasoning_content": "hard"},
                    model_fields_set={"reasoning_content"},
                )
            )

        async def acompletion(**params):
            return _stream()

        monkeypatch.setattr(fake, "acompletion", acompletion)
        provider = module.LiteLLMProvider(model="openai/gpt-4o", api_key="k")
        chunks = []
        async for chunk in provider._stream_chat([{"role": "user", "content": "q"}]):
            chunks.append(chunk)

        assert chunks == ["answer"]
        assert provider._last_assistant_extra_fields == {
            "reasoning_content": "think hard",
            "_kt_assistant_segments": [
                {
                    "type": "reasoning",
                    "source": "reasoning_content",
                    "text": "think hard",
                },
                {"type": "text", "text": "answer"},
            ],
        }

    async def test_empty_reasoning_not_packed(self, lpm, monkeypatch):
        module, fake = lpm

        async def _stream():
            yield _Chunk(_Delta(content="answer"))

        async def acompletion(**params):
            return _stream()

        monkeypatch.setattr(fake, "acompletion", acompletion)
        provider = module.LiteLLMProvider(model="openai/gpt-4o", api_key="k")
        async for _ in provider._stream_chat([{"role": "user", "content": "q"}]):
            pass

        assert provider._last_assistant_extra_fields == {}


class TestCompleteReasoningCapture:
    async def test_reasoning_fields_packed(self, lpm, monkeypatch):
        module, fake = lpm
        message = _Message(
            content="answer",
            model_extra={"reasoning_content": "private"},
            model_fields_set={"reasoning_content"},
        )

        async def acompletion(**params):
            return _Response(message)

        monkeypatch.setattr(fake, "acompletion", acompletion)
        provider = module.LiteLLMProvider(model="openai/gpt-4o", api_key="k")
        response = await provider._complete_chat([{"role": "user", "content": "q"}])

        assert response.content == "answer"
        assert provider._last_assistant_extra_fields == {
            "reasoning_content": "private",
            "_kt_assistant_segments": [
                {"type": "reasoning", "source": "reasoning_content", "text": "private"},
                {"type": "text", "text": "answer"},
            ],
        }
        assert provider._last_usage["prompt_tokens"] == 10


def _call():
    function = SimpleNamespace(name="bash", arguments="{}")
    return SimpleNamespace(id="c1", index=0, function=function)


@pytest.mark.parametrize("streaming", [True, False])
class TestOutcome:
    """LiteLLM reports a declined answer as ``content_filter`` for every provider."""

    async def _ask(self, lpm, monkeypatch, streaming, *, content, calls, **choice):
        module, sdk = lpm
        message = _Message(content, refusal=None)
        message.tool_calls = calls

        async def reply(**params):
            if not streaming:
                response = _Response(message)
                response.choices = [SimpleNamespace(message=message, **choice)]
                return response

            async def chunks():
                delta = _Delta(content, calls)
                yield SimpleNamespace(
                    choices=[SimpleNamespace(delta=delta, finish_reason=None)]
                )
                yield SimpleNamespace(
                    choices=[SimpleNamespace(delta=_Delta(), **choice)]
                )

            return chunks()

        monkeypatch.setattr(sdk, "acompletion", reply)
        provider = module.LiteLLMProvider(model="anthropic/claude", api_key="k")
        provider._last_tool_calls = ["from the previous turn"]
        history = [{"role": "user", "content": "q"}]
        if streaming:
            text = "".join([chunk async for chunk in provider.chat(history)])
        else:
            text = (await provider.chat_complete(history)).content
        return provider, text

    async def test_a_filtered_answer_runs_no_tool(self, lpm, monkeypatch, streaming):
        with pytest.raises(UnusableResponseError) as caught:
            await self._ask(
                lpm,
                monkeypatch,
                streaming,
                content="partial",
                calls=[_call()],
                finish_reason="content_filter",
                provider_specific_fields={"native_finish_reason": "refusal"},
            )
        assert caught.value.reason == "content_filter" and caught.value.keep_text
        assert "anthropic/claude (content_filter, refusal)." in str(caught.value)

    async def test_an_empty_truncated_answer_names_the_limit(
        self, lpm, monkeypatch, streaming
    ):
        with pytest.raises(UnusableResponseError, match="whole output limit"):
            await self._ask(
                lpm,
                monkeypatch,
                streaming,
                content="",
                calls=None,
                finish_reason="length",
            )

    @pytest.mark.parametrize("finish_reason", ["unheard_of", None, "tool_calls"])
    async def test_other_reasons_keep_the_tool_calls(
        self, lpm, monkeypatch, streaming, finish_reason
    ):
        provider, text = await self._ask(
            lpm,
            monkeypatch,
            streaming,
            content="ok",
            calls=[_call()],
            finish_reason=finish_reason,
        )
        assert text == "ok"
        assert [call.name for call in provider.last_tool_calls] == ["bash"]
