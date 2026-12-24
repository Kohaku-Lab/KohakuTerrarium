"""Unit tests for ``llm/openai/ws.py`` and OpenAIProvider websocket mode."""

import asyncio
import inspect
import json

import pytest
from openai.resources.responses import AsyncResponses
from openai.types.responses import ResponseUsage
from websockets import serve

from kohakuterrarium.llm.base import ToolSchema
from kohakuterrarium.llm.openai.provider import OpenAIProvider
from kohakuterrarium.llm.openai.ws import build_ws_request
from kohakuterrarium.llm.responses.ws import ResponsesWSError
from kohakuterrarium.llm.stream.tool_progress import observe_tool_call_progress

pytestmark = pytest.mark.real_llm_provider


class Ev:
    def __init__(self, **kwargs):
        self.__dict__.update(kwargs)


class FakeWSConnection:
    def __init__(self):
        self.sent = []
        self.scripts = []
        self.closed = False

    async def send(self, event):
        self.sent.append(event)

    def __aiter__(self):
        events = self.scripts.pop(0) if self.scripts else []

        async def gen():
            for e in events:
                if isinstance(e, BaseException):
                    raise e
                yield e

        return gen()

    async def close(self):
        self.closed = True


class FakeWSManager:
    def __init__(self, connection):
        self.connection = connection

    async def enter(self):
        return self.connection


class FakeResponses:
    def __init__(self):
        self.connection = FakeWSConnection()
        self.connect_exc: Exception | None = None
        self.connect_kwargs = None
        self.connect_calls = 0

    def connect(self, **kwargs):
        self.connect_calls += 1
        if self.connect_exc is not None:
            raise self.connect_exc
        self.connect_kwargs = kwargs
        return FakeWSManager(self.connection)


class FakeCompletions:
    def __init__(self):
        self.kwargs = None

    async def create(self, **kwargs):
        self.kwargs = kwargs

        async def _empty():
            if False:  # pragma: no cover - async generator shape
                yield

        return _empty()


class FakeClient:
    def __init__(self):
        self.responses = FakeResponses()
        self.chat = Ev(completions=FakeCompletions())


def make_provider(**kwargs) -> OpenAIProvider:
    provider = OpenAIProvider(api_key="sk-test", **{"model": "gpt-x", **kwargs})
    provider._client = FakeClient()
    return provider


def completed(resp_id="r1"):
    usage = Ev(
        input_tokens=7,
        output_tokens=2,
        total_tokens=9,
        input_tokens_details=Ev(cached_tokens=1),
    )
    return Ev(
        type="response.completed", response=Ev(id=resp_id, output=[], usage=usage)
    )


MESSAGES = [
    {"role": "system", "content": "SYS"},
    {"role": "user", "content": "hi"},
]


class TestBuildWsRequest:
    @pytest.mark.parametrize("dialect,sent", [("gemini", False), ("generic", True)])
    def test_cloned_provider_cache_key_uses_dialect(self, dialect, sent):
        provider = make_provider(api_dialect=dialect)
        provider.prompt_cache_key = "session"
        clone = provider.with_model("alternate")
        event, _ = build_ws_request(clone, MESSAGES, None, {})
        assert event.get("prompt_cache_key") == ("session" if sent else None)

    @pytest.mark.parametrize(
        "model, configured, override, expected",
        [
            ("alias", True, {}, True),
            ("alias", False, {"responses_reasoning_replay": True}, True),
            ("alias", True, {"responses_reasoning_replay": False}, False),
            ("gpt-x", True, {"responses_reasoning_replay": None}, False),
            ("deepseek-flash", False, {"responses_reasoning_replay": None}, True),
        ],
    )
    def test_replay_capability_uses_effective_options_and_stays_off_wire(
        self, model, configured, override, expected
    ):
        provider = OpenAIProvider(
            api_key="sk-test",
            model=model,
            extra_body={"responses_reasoning_replay": configured},
        )
        messages = [{"role": "assistant", "content": "", "reasoning_content": "Think"}]
        kwargs = {"extra_body": override}
        event, items = build_ws_request(provider, messages, None, kwargs)
        assert bool(items) is expected
        if expected:
            assert items[0]["content"] == [{"type": "reasoning_text", "text": "Think"}]
        assert "responses_reasoning_replay" not in event
        assert provider.extra_body["responses_reasoning_replay"] is configured

    @pytest.mark.parametrize(
        "configured, override, expected_reasoning",
        [
            ("deepseek-flash", "gpt-6-astra", False),
            ("gpt-6-astra", "deepseek-flash", True),
            ("gpt-6-astra", None, False),
            ("deepseek-flash", None, True),
        ],
    )
    def test_reasoning_uses_effective_model(
        self, configured, override, expected_reasoning
    ):
        provider = OpenAIProvider(api_key="sk-test", model=configured)
        messages = [
            {
                "role": "assistant",
                "content": "Done",
                "reasoning_content": "Inspect files",
            }
        ]
        event, items = build_ws_request(
            provider, messages, None, {"model": override} if override else {}
        )
        assert event["model"] == (override or configured)
        expected = [
            {"role": "assistant", "content": [{"type": "output_text", "text": "Done"}]}
        ]
        if expected_reasoning:
            expected.insert(
                0,
                {
                    "type": "reasoning",
                    "summary": [],
                    "content": [{"type": "reasoning_text", "text": "Inspect files"}],
                },
            )
        assert items == expected

    def test_multiple_system_messages_are_joined(self):
        provider = make_provider(extra_body={"websocket_mode": True})
        messages = [
            {"role": "system", "content": "PRIMARY"},
            {"role": "system", "content": "SECONDARY"},
            {"role": "user", "content": "hi"},
            {"role": "system", "content": [{"type": "text", "text": "LATE"}]},
            {"role": "system", "content": ""},
            {"role": "system", "content": None},
        ]

        event, items = build_ws_request(provider, messages, None, {})

        assert event["instructions"] == "PRIMARY\n\nSECONDARY\n\nLATE"
        assert [i["role"] for i in items] == ["user"]

    def test_blank_system_messages_send_no_instructions(self):
        provider = make_provider(extra_body={"websocket_mode": True})
        messages = [
            {"role": "system", "content": " "},
            {"role": "user", "content": "hi"},
        ]

        event, _ = build_ws_request(provider, messages, None, {})

        assert "instructions" not in event

    def test_splits_instructions_and_maps_fields(self):
        provider = make_provider(
            temperature=0.3,
            max_tokens=512,
            extra_body={
                "websocket_mode": True,
                "reasoning": {"enabled": True, "effort": "high"},
                "service_tier": "priority",
            },
        )
        tools = [ToolSchema(name="t", description="d", parameters={"type": "object"})]

        event, items = build_ws_request(provider, MESSAGES, tools, {})

        assert event["model"] == "gpt-x"
        assert event["instructions"] == "SYS"
        assert event["store"] is False
        assert event["temperature"] == 0.3
        assert event["max_output_tokens"] == 512
        assert event["tools"] == [
            {
                "type": "function",
                "name": "t",
                "description": "d",
                "parameters": {"type": "object"},
                "strict": False,
            }
        ]
        # ``enabled`` is OpenRouter-unified, not a Responses API field.
        assert event["reasoning"] == {"effort": "high"}
        assert event["service_tier"] == "priority"
        assert "websocket_mode" not in event
        assert items == [
            {"role": "user", "content": [{"type": "input_text", "text": "hi"}]}
        ]


def over_ws(*scripts, **kwargs):
    """A provider in socket mode that reads one script for each turn."""
    provider = make_provider(websocket_mode=True, **kwargs)
    connection = provider._client.responses.connection
    connection.scripts = list(scripts)
    return provider, connection


async def turn(provider, messages=MESSAGES, **options):
    return [chunk async for chunk in provider.chat(messages, **options)]


def said(kind, words):
    return Ev(type=f"response.{kind}.delta", delta=words)


def called(name):
    item = Ev(type="function_call", call_id=name, name=name, arguments="{}")
    return Ev(type="response.output_item.done", item=item)


def asked_over_http(provider):
    return provider._client.chat.completions.kwargs


async def test_an_event_of_more_than_one_mib_arrives_through_the_real_sdk():
    text = "x" * (1024 * 1024 + 1)
    submissions = []

    async def respond(socket):
        submissions.append(json.loads(await socket.recv()))
        await socket.send(
            json.dumps({"type": "response.output_text.delta", "delta": text})
        )
        await socket.send(
            json.dumps(
                {
                    "type": "response.completed",
                    "response": {"id": "large-response", "output": []},
                }
            )
        )
        await socket.wait_closed()

    async with serve(respond, "127.0.0.1", 0) as server:
        port = server.sockets[0].getsockname()[1]
        provider = OpenAIProvider(
            api_key="test",
            model="test",
            base_url=f"http://127.0.0.1:{port}/v1",
            websocket_mode=True,
        )
        try:
            chunks = [chunk async for chunk in provider.chat(MESSAGES)]
            assert chunks == [text]
            assert len(submissions) == 1
            assert submissions[0]["type"] == "response.create"
        finally:
            await provider.close()


async def test_an_answer_keeps_its_words_calls_and_reasoning_in_order():
    provider, _ = over_ws(
        [
            said("reasoning_text", "think "),
            said("reasoning_text", "1"),
            said("output_text", "answer 1"),
            called("read"),
            said("reasoning_text", "think 2"),
            said("reasoning_summary_text", "summary"),
            completed(),
        ]
    )
    assert await turn(provider) == ["answer 1"]
    assert [(c.id, c.name, c.arguments) for c in provider.last_tool_calls] == [
        ("read", "read", "{}")
    ]
    assert provider.last_assistant_extra_fields == {
        "reasoning_content": "think 1think 2",
        "reasoning_summary": "summary",
        "_kt_assistant_segments": [
            {"type": "reasoning", "source": "responses_text", "text": "think 1"},
            {"type": "text", "text": "answer 1"},
            {"type": "tool_call_ref", "call_id": "read"},
            {"type": "reasoning", "source": "responses_text", "text": "think 2"},
            {"type": "reasoning", "source": "responses_summary", "text": "summary"},
        ],
    }
    assert asked_over_http(provider) is None


async def test_a_call_is_reported_while_it_is_written():
    item = Ev(type="function_call", call_id="c1", name="write", arguments="")
    added = Ev(type="response.output_item.added", output_index=0, item=item)
    delta = said("function_call_arguments", "x" * 3000)
    delta.output_index = 0
    provider, _ = over_ws([added, delta, completed()])
    seen = []

    async def record(report):
        seen.append(report)

    with observe_tool_call_progress(record):
        await turn(provider)
    assert [(one["name"], one["chars"]) for one in seen] == [
        ("write", 0),
        ("write", 3000),
    ]


async def test_usage_names_reasoning_tokens_only_when_the_server_does():
    usage = ResponseUsage.model_validate(
        {
            "input_tokens": 1200,
            "input_tokens_details": {"cached_tokens": 1024, "cache_write_tokens": 0},
            "output_tokens": 310,
            "output_tokens_details": {"reasoning_tokens": 256},
            "total_tokens": 1510,
        }
    )
    response = Ev(id="r1", output=[], usage=usage)
    provider, _ = over_ws(
        [Ev(type="response.completed", response=response)], [completed()]
    )
    await turn(provider)
    assert provider.last_usage == {
        "prompt_tokens": 1200,
        "completion_tokens": 310,
        "total_tokens": 1510,
        "cached_tokens": 1024,
        "reasoning_tokens": 256,
    }
    await turn(provider)
    assert provider.last_usage == {
        "prompt_tokens": 7,
        "completion_tokens": 2,
        "total_tokens": 9,
        "cached_tokens": 1,
    }


async def test_a_new_connection_gets_the_reasoning_as_it_is_now():
    provider, connection = over_ws(
        [said("reasoning_text", "Think"), completed()],
        [completed("r2")],
        [completed("r3")],
        extra_body={"responses_reasoning_replay": True},
    )
    await turn(provider)
    answered = {"role": "assistant", "content": ""}
    answered.update(provider.last_assistant_extra_fields)
    history = [*MESSAGES, answered, {"role": "user", "content": "Continue"}]
    await provider._ws_session.close()
    for reasoning in ("Think", "Edited"):
        answered["reasoning_content"] = reasoning
        await turn(provider, history)
        assert "previous_response_id" not in connection.sent[-1]
        assert connection.sent[-1]["input"][1]["content"] == [
            {"type": "reasoning_text", "text": reasoning}
        ]


async def test_without_a_socket_the_turn_goes_over_http():
    provider = make_provider(
        extra_body={"websocket_mode": True, "responses_reasoning_replay": True}
    )
    provider._client.responses.connect_exc = ConnectionError("no upgrade")
    await turn(provider)
    sent = asked_over_http(provider)
    assert sent["model"] == "gpt-x"
    assert not {"websocket_mode", "responses_reasoning_replay"} & set(
        sent.get("extra_body", {})
    )


async def test_connect_kwargs_match_the_installed_sdk_signature():
    provider, _ = over_ws([completed()])
    await turn(provider)
    kwargs = provider._client.responses.connect_kwargs
    assert kwargs["max_retries"] == 0
    inspect.signature(AsyncResponses.connect).bind(None, **kwargs)


async def test_an_sdk_too_old_for_sockets_is_told_once_and_not_tried_again(caplog):
    provider, _ = over_ws()
    provider._client.responses.connect_exc = TypeError(
        "AsyncResponses.connect() got an unexpected keyword argument 'max_retries'"
    )
    await turn(provider)
    await turn(provider)
    assert asked_over_http(provider) is not None
    told = [r for r in caplog.records if "openai>=2.32.0" in r.getMessage()]
    assert [record.levelname for record in told] == ["WARNING"]
    assert provider._client.responses.connect_calls == 1


@pytest.mark.parametrize("started", [False, True])
async def test_a_turn_that_may_have_run_is_sent_twice_at_most(started):
    events = [Ev(type="response.created")] if started else []
    provider, connection = over_ws([*events, TimeoutError("upstream timeout")])
    with pytest.raises(ResponsesWSError):
        await turn(provider)
    assert len(connection.sent) == 2
    assert connection.closed
    assert asked_over_http(provider) is None


async def test_a_cancelled_turn_closes_the_socket_and_is_not_sent_again():
    provider, connection = over_ws([asyncio.CancelledError()])
    with pytest.raises(asyncio.CancelledError):
        await turn(provider)
    assert connection.closed
    assert len(connection.sent) == 1
    assert asked_over_http(provider) is None


async def test_a_reader_that_leaves_early_closes_the_socket():
    provider, connection = over_ws([said("output_text", "partial")])
    stream = provider.chat(MESSAGES)
    assert await anext(stream) == "partial"
    await stream.aclose()
    assert connection.closed
    assert len(connection.sent) == 1
    assert asked_over_http(provider) is None


NEXT = {"role": "user", "content": "next"}


@pytest.mark.parametrize("model", ["gpt-x", "deepseek-flash"])
@pytest.mark.parametrize("edit", [None, "content", "reasoning_content"])
async def test_only_the_new_message_is_sent_unless_the_answer_was_edited(model, edit):
    plan, words = said("reasoning_text", "plan"), said("output_text", "original")
    provider, connection = over_ws([plan, words, completed("r1")], [completed("r2")])
    await turn(provider, model=model)
    answered = {"role": "assistant", "content": "original", "reasoning_content": "plan"}
    if edit:
        answered[edit] = "edited"
    history = [*MESSAGES, answered, NEXT]
    await turn(provider, history, model=model)
    sent = connection.sent[1]
    # Only a model that gets its reasoning back notices an edit of it.
    if edit == "content" or (edit and model == "deepseek-flash"):
        assert "previous_response_id" not in sent
        whole = build_ws_request(provider, history, None, {"model": model})[1]
        assert sent["input"] == whole
    else:
        assert sent["previous_response_id"] == "r1"
        assert sent["input"] == [
            {"role": "user", "content": [{"type": "input_text", "text": "next"}]}
        ]


async def test_a_model_changed_during_the_answer_gets_the_whole_history():
    plan, words = said("reasoning_text", "plan"), said("output_text", "answer")
    provider, connection = over_ws([plan, words, completed("r1")], [completed("r2")])
    provider.config.model = "deepseek-flash"
    async for _ in provider.chat(MESSAGES):
        provider.config.model = "gpt-x"
    answered = {"role": "assistant", "content": "answer", "reasoning_content": "plan"}
    history = [*MESSAGES, answered, NEXT]
    await turn(provider, history)
    assert "previous_response_id" not in connection.sent[-1]
    whole = build_ws_request(provider, history, None, {})[1]
    assert connection.sent[-1]["input"] == whole


async def test_a_sibling_uses_a_socket_of_its_own():
    provider, connection = over_ws([completed("r1")], [completed("r2")])
    await turn(provider)
    sibling = provider.with_model("gpt-y")
    await turn(sibling)
    assert provider._client.responses.connect_calls == 2
    assert connection.sent[1]["model"] == "gpt-y"
    assert "previous_response_id" not in connection.sent[1]
