"""When a turn over the socket is sent again, and what the reader sees of it."""

import asyncio
from copy import deepcopy

import httpx
import pytest
from openai import APIConnectionError

from kohakuterrarium.bootstrap.tools import create_tool
from kohakuterrarium.core.config.types import ToolConfigItem
from kohakuterrarium.llm.codex.provider import CodexOAuthProvider
from kohakuterrarium.llm.openai.provider import OpenAIProvider
from kohakuterrarium.llm.recovery.errors import RetryPolicy
from kohakuterrarium.llm.recovery.status import observe_model_recovery
from kohakuterrarium.llm.responses.ws import ResponsesWSError
from tests.helpers.models.native_image_gen import NativeImageGenTool
from tests.helpers.models.response_socket import (
    ASSIST1,
    MESSAGES,
    USER1,
    USER2,
    Ev,
    Session,
    Socket,
    called,
    completed,
    over_ws,
    said,
    turn,
)

pytestmark = [
    pytest.mark.real_llm_provider,
    pytest.mark.usefixtures("native_image_gen"),
]

LOST = ConnectionError("lost")
CREATED = Ev(type="response.created")
IMAGE = {"type": "image_generation"}
PAID_IMAGE = {**IMAGE, "request_replay": "forbid"}


@pytest.fixture(params=[OpenAIProvider, CodexOAuthProvider])
def provider(request):
    policy = {"max_retries": 3, "base_delay": 0, "jitter": 0}
    made = request.param(
        api_key="test", model="gpt-x", websocket_mode=True, retry_policy=policy
    )
    over_ws(made)
    return made


@pytest.fixture
def socket(provider):
    return provider._client.connection


def why_stopped(caplog):
    message = "Responses WS recovery stopped"
    return next(record for record in caplog.records if record.msg == message)


@pytest.mark.parametrize("shape", ["dict", "object", "flat", "mixed"])
async def test_an_answer_the_server_forgot_is_replaced_by_the_whole_history(shape):
    fields = {"code": "previous_response_not_found", "message": "Missing response"}
    event = Ev(type="error", status=400)
    if shape == "flat":
        event.__dict__.update(fields)
    else:
        event.error = Ev(**fields) if shape == "object" else fields
        if shape == "mixed":
            event.code = event.message = None
    first = Socket([completed("r1")], [event], [completed("r2")])
    session = Session(first)
    base = {"model": "m", "background": True, "tools": [PAID_IMAGE]}
    await session.run([USER1], base=base)
    session.ws.record_assistant_echo([ASSIST1])
    await session.run([USER1, ASSIST1, USER2], base=base)
    assert first.sent[-1]["input"] == ["PAIRED", USER1, ASSIST1, USER2]
    assert "previous_response_id" not in first.sent[-1]
    assert len(first.sent) == 3 and session.opened == 1


EXPIRED = {"code": "websocket_connection_limit_reached", "message": "Expired"}


async def test_a_socket_at_the_end_of_its_time_is_left_also_without_a_replay():
    event = Ev(type="error", status=400, error=EXPIRED)
    first = Socket([event])
    session = Session(first)
    with pytest.raises(ResponsesWSError) as caught:
        await session.run([USER1], base={"model": "m", "background": True})
    assert first.closed and first.send_attempts == 1
    assert (caught.value.code, caught.value.status_code) == (EXPIRED["code"], 400)
    assert caught.value.raw_event is event


async def test_a_connection_near_its_end_is_replaced_between_two_requests():
    first, second = Socket([completed("r1")]), Socket([completed("r2")])
    session = Session(first, second)
    await session.run([USER1])
    session.ws.record_assistant_echo([ASSIST1])
    session.ws.connection_seconds = 0
    await session.run([USER1, ASSIST1, USER2])
    assert first.closed and len(first.sent) == 1
    [request] = second.sent
    assert request["input"] == ["PAIRED", USER1, ASSIST1, USER2]
    assert "previous_response_id" not in request


@pytest.mark.parametrize("end", [LOST, Ev(type="error", status=400, error=EXPIRED)])
async def test_nothing_of_a_lost_attempt_is_left_in_the_next(provider, socket, end):
    socket.scripts = [
        [CREATED, said("discarded", "reasoning_text"), called("must_not_run"), end],
        [said("answer"), completed("recovered")],
        [completed("r3")],
    ]
    assert await turn(provider) == ["answer"]
    assert provider.last_tool_calls == []
    assert "discarded" not in str(provider.last_assistant_extra_fields)
    assert len(socket.sent) == 2 and socket.sent[0] == socket.sent[1]
    answered = {"role": "assistant", "content": "answer"}
    await turn(provider, [*MESSAGES, answered, {"role": "user", "content": "next"}])
    assert socket.sent[2]["previous_response_id"] == "recovered"


async def test_after_words_reached_the_reader_nothing_is_sent_again(
    provider, socket, caplog
):
    socket.scripts = [[said("partial"), LOST]]
    chunks = []
    with pytest.raises(ResponsesWSError):
        async for chunk in provider.chat(MESSAGES):
            chunks.append(chunk)
    assert chunks == ["partial"] and len(socket.sent) == 1
    assert why_stopped(caplog).stop_reason == "content_delivered"


class TestToolsTheServerRuns:
    @pytest.mark.parametrize(
        "kind", ["image_generation", "mcp", "future_tool", "function"]
    )
    @pytest.mark.parametrize("policy", [None, "allow", "forbid"])
    async def test_a_forbidden_one_is_never_run_twice(
        self, provider, socket, kind, policy, caplog
    ):
        spec = {"type": kind, "name": "test_tool"}
        if policy is not None:
            spec["request_replay"] = policy
        provider.extra_body["tools"] = [spec]
        socket.scripts = [[LOST], [completed("ok")]]
        if policy == "forbid" and kind != "function":
            with pytest.raises(ResponsesWSError):
                await turn(provider)
            assert len(socket.sent) == 1
            stopped = why_stopped(caplog)
            assert stopped.stop_reason == "tool_replay_forbidden"
            assert stopped.blocked_tools == ["test_tool"]
        else:
            assert await turn(provider) == []
            assert len(socket.sent) == 2
        assert all("request_replay" not in sent["tools"][0] for sent in socket.sent)
        assert provider.extra_body["tools"] == [spec]

    async def test_an_argument_of_that_name_stays(self, provider, socket):
        takes = {"properties": {"request_replay": {"type": "string"}}}
        spec = {"type": "function", "name": "own", "parameters": takes}
        provider.extra_body["tools"] = [{**spec, "request_replay": "allow"}]
        socket.scripts = [[completed("ok")]]
        await turn(provider)
        assert socket.sent[0]["tools"] == [spec]

    @pytest.mark.parametrize("policy", [True, "maybe", None, {"allow": True}])
    async def test_an_unclear_rule_is_refused_before_anything_is_sent(
        self, provider, socket, policy
    ):
        provider.extra_body["tools"] = [{**IMAGE, "request_replay": policy}]
        with pytest.raises(ValueError, match="request_replay"):
            await turn(provider)
        assert socket.sent == []

    async def test_an_allowed_one_is_run_twice_at_most(self, provider, socket, caplog):
        provider.extra_body["tools"] = [IMAGE]
        socket.scripts = [[LOST], [LOST], [completed("unused")]]
        with pytest.raises(ResponsesWSError):
            await turn(provider)
        assert len(socket.sent) == 2
        stopped = why_stopped(caplog)
        assert stopped.stop_reason == "uncertain_replay_exhausted"
        assert stopped.uncertain_replays == 1

    async def test_a_rule_changed_meanwhile_holds_from_the_next_turn(
        self, provider, socket
    ):
        spec = {**IMAGE, "request_replay": "allow"}
        provider.extra_body["tools"] = [spec]
        socket.scripts = [[LOST], [completed("ok")], [LOST]]

        async def forbid(payload):
            if payload["phase"]:
                spec["request_replay"] = "forbid"

        with observe_model_recovery(forbid):
            assert await turn(provider) == []
        assert len(socket.sent) == 2
        with pytest.raises(ResponsesWSError):
            await turn(provider)
        assert len(socket.sent) == 3

    @pytest.mark.parametrize("provider", [CodexOAuthProvider], indirect=True)
    @pytest.mark.parametrize("policy", ["allow", "forbid"])
    async def test_the_config_of_a_creature_goes_before_the_tool(
        self, provider, socket, policy
    ):
        options = {"request_replay": policy}
        item = ToolConfigItem(name="image_gen", type="builtin", options=options)
        tool = create_tool(item, None, strict=True)
        tool.request_replay = "forbid" if policy == "allow" else "allow"
        socket.scripts = [[LOST], [completed("ok")]]
        if policy == "forbid":
            with pytest.raises(ResponsesWSError):
                await turn(provider, provider_native_tools=[tool])
        else:
            await turn(provider, provider_native_tools=[tool])
        assert len(socket.sent) == (1 if policy == "forbid" else 2)
        assert "request_replay" not in socket.sent[0]["tools"][0]

    @pytest.mark.parametrize("provider", [CodexOAuthProvider], indirect=True)
    async def test_a_picture_of_a_lost_attempt_is_never_shown(self, provider):
        def made(name):
            item = Ev(type="image_generation_call", id=name, result=name)
            return Ev(type="response.output_item.done", item=item)

        shown = []

        class Watched(Socket):
            async def __aiter__(self):
                for event in self.scripts.pop(0):
                    shown.append(list(provider.last_assistant_content_parts or []))
                    if event is LOST:
                        raise LOST
                    yield event

        watched = Watched([made("abandoned"), LOST], [made("kept"), completed("ok")])
        provider._client.connection = watched
        await turn(provider, provider_native_tools=[NativeImageGenTool()])
        assert shown == [[], [], [], []]
        [part] = provider.last_assistant_content_parts
        assert part.source_name == "kept"
        assert len(watched.sent) == 2

    async def test_the_rule_of_kt_is_not_sent_over_http(self, provider):
        provider._client.connect_exc = ConnectionError("no socket")
        provider.extra_body["tools"] = [PAID_IMAGE]
        assert await turn(provider) == []
        assert provider._client.over_http["extra_body"]["tools"] == [IMAGE]
        assert provider.extra_body["tools"] == [PAID_IMAGE]


class TestTheBudget:
    async def test_none_means_no_replay(self, provider, socket):
        provider._retry_policy = RetryPolicy(max_retries=0)
        socket.scripts = [[LOST], [completed("unused")]]
        with pytest.raises(ResponsesWSError):
            await turn(provider)
        assert len(socket.sent) == 1

    async def test_a_forgotten_answer_and_a_lost_socket_in_one_turn(
        self, provider, socket
    ):
        socket.scripts = [
            [said("first"), completed("r1")],
            [Ev(type="error", error={"code": "previous_response_not_found"})],
            [CREATED, LOST],
            [said("second"), completed("r2")],
            [completed("r3")],
        ]
        assert await turn(provider) == ["first"]
        history = [
            *MESSAGES,
            {"role": "assistant", "content": "first"},
            {"role": "user", "content": "next"},
        ]
        assert await turn(provider, history) == ["second"]
        assert socket.sent[1]["previous_response_id"] == "r1"
        assert "previous_response_id" not in socket.sent[2]
        assert socket.sent[2] == socket.sent[3]
        history += [
            {"role": "assistant", "content": "second"},
            {"role": "user", "content": "last"},
        ]
        assert await turn(provider, history) == []
        assert socket.sent[4]["previous_response_id"] == "r2"

    async def test_it_goes_on_over_http_and_the_sdk_adds_none_of_its_own(
        self, provider
    ):
        client = provider._client
        client.connect_exc = ConnectionError("handshake failed")
        asked, options, phases = [], [], []

        async def create(**kwargs):
            asked.append(kwargs)
            raise APIConnectionError(request=httpx.Request("POST", "http://localhost"))

        def with_options(**kwargs):
            options.append(kwargs)
            return client

        async def notify(payload):
            phases.append(payload["phase"])

        client.with_options = with_options
        client.responses.create = client.chat.completions.create = create
        with observe_model_recovery(notify), pytest.raises(APIConnectionError):
            await turn(provider)
        assert (len(asked), client.connect_calls) == (4, 2)
        assert phases[-1] is None
        if isinstance(provider, CodexOAuthProvider):
            assert options == [{"max_retries": 0}] * 4

    async def test_a_cancel_while_waiting_sends_nothing_more(self, provider, socket):
        provider._retry_policy = RetryPolicy(max_retries=3, base_delay=60, jitter=0)
        socket.scripts = [[CREATED, LOST]]
        waiting, phases = asyncio.Event(), []

        async def notify(payload):
            phases.append(payload["phase"])
            if payload["phase"] == "waiting":
                waiting.set()

        async def run():
            with observe_model_recovery(notify):
                await turn(provider)

        task = asyncio.create_task(run())
        await asyncio.wait_for(waiting.wait(), 10)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert phases == ["waiting", None]
        assert len(socket.sent) == 1 and socket.closed


async def test_the_second_request_is_the_first_whatever_changed_meanwhile(
    provider, socket
):
    messages = deepcopy(MESSAGES)
    provider.extra_body["metadata"] = {"tag": "original"}
    socket.scripts = [[LOST], [completed("ok")]]

    async def change(payload):
        if payload["phase"]:
            messages[-1]["content"] = "changed"
            provider.extra_body["metadata"]["tag"] = "changed"
            provider.config.model = "different"

    with observe_model_recovery(change):
        await turn(provider, messages)
    assert len(socket.sent) == 2 and socket.sent[0] == socket.sent[1]
    assert socket.sent[1]["metadata"] == {"tag": "original"}


@pytest.mark.parametrize(
    ("kind", "response", "code", "status"),
    [
        (
            "response.failed",
            {"error": {"code": "invalid_request", "message": "no", "status": 400}},
            "invalid_request",
            400,
        ),
        (
            "response.incomplete",
            {"incomplete_details": {"reason": "max_output_tokens"}},
            "max_output_tokens",
            None,
        ),
    ],
)
async def test_the_reason_of_a_bad_end_is_kept(
    provider, socket, kind, response, code, status
):
    event = Ev(type=kind, response=response)
    socket.scripts = [[CREATED, said("half"), event]]
    with pytest.raises(ResponsesWSError) as caught:
        await turn(provider)
    failure = caught.value
    assert failure.raw_event is event and failure.last_event_type == kind
    assert (failure.code, failure.status_code) == (code, status)
    assert len(socket.sent) == 1


OVERFLOW = {"code": "context_length_exceeded", "message": "too long"}


@pytest.fixture
def rescues(provider):
    """How often the provider asked for a shorter conversation."""
    asked = []

    async def rescue():
        asked.append(1)
        return MESSAGES

    provider._overflow_rescue = rescue
    return asked


@pytest.mark.parametrize("shape", ["response.failed", "error"])
@pytest.mark.parametrize(
    ("before", "recovers"),
    [
        ([], True),
        (["response.created", "response.in_progress"], True),
        (["response.queued", "codex.rate_limits"], True),
        (["response.created", "response.reasoning_text.delta"], False),
        (["response.created", "response.output_item.added"], False),
        (["response.future_frame"], False),
    ],
)
async def test_too_long_a_conversation_is_shortened_until_an_answer_starts(
    provider, socket, rescues, shape, before, recovers
):
    failure = (
        Ev(type=shape, status=400, error=OVERFLOW)
        if shape == "error"
        else Ev(type=shape, response=Ev(error=OVERFLOW))
    )
    socket.scripts = [
        [*(Ev(type=kind, delta="d") for kind in before), failure],
        [said("answer"), completed("ok")],
    ]
    history = [MESSAGES[0], {"role": "user", "content": "old"}, *MESSAGES[1:]]
    if recovers:
        assert await turn(provider, history) == ["answer"]
        assert rescues == [1] and len(socket.sent) == 2
        assert "old" not in str(socket.sent[1]["input"])
    else:
        with pytest.raises(ResponsesWSError):
            await turn(provider, history)
        assert rescues == [] and len(socket.sent) == 1


async def test_a_lost_socket_is_no_overflow_whatever_its_words(
    provider, socket, rescues
):
    socket.scripts = [[CREATED, ConnectionError("context_length_exceeded")]] * 4
    with pytest.raises(ResponsesWSError):
        await turn(provider)
    assert rescues == []
