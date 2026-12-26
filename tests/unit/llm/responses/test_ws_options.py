"""How a socket is opened: the settings of ``websocket_connection_options``."""

import json

import pytest
from websockets import serve

from kohakuterrarium.llm.codex.provider import CodexOAuthProvider
from kohakuterrarium.llm.openai.provider import OpenAIProvider
from kohakuterrarium.llm.responses.ws import ResponsesWSError
from tests.helpers.models.response_socket import completed, over_ws, turn

pytestmark = pytest.mark.real_llm_provider


@pytest.fixture(params=[OpenAIProvider, CodexOAuthProvider])
def provider_type(request):
    return request.param


async def test_an_event_of_more_than_one_mib_arrives_through_the_real_sdk(
    provider_type,
):
    text, asked = "x" * (1024 * 1024 + 1), []

    async def respond(socket):
        asked.append(json.loads(await socket.recv()))
        end = {"type": "response.completed", "response": {"id": "r", "output": []}}
        for event in ({"type": "response.output_text.delta", "delta": text}, end):
            await socket.send(json.dumps(event))
        await socket.wait_closed()

    async with serve(respond, "127.0.0.1", 0) as server:
        port = server.sockets[0].getsockname()[1]
        provider = provider_type(
            api_key="test",
            model="test",
            base_url=f"http://127.0.0.1:{port}/v1",
            websocket_mode=True,
        )
        try:
            assert await turn(provider) == [text]
        finally:
            await provider.close()
    assert [request["type"] for request in asked] == ["response.create"]


@pytest.mark.parametrize(
    "options",
    [
        [],
        True,
        "default",
        {"proxy": None},
        {"additional_headers": {}},
        {"max_size": True},
        {"max_size": 0},
        {"max_size": 1.5},
        {"max_queue": False},
        {"max_queue": -1},
        {"max_queue": [16, 4]},
        {"write_limit": None},
        {"write_limit": True},
        {"write_limit": 0},
        {"open_timeout": True},
        {"open_timeout": 0},
        {"ping_interval": -1},
        {"ping_timeout": float("nan")},
        {"close_timeout": float("inf")},
        {"close_timeout": "10"},
        {"compression": False},
        {"compression": "gzip"},
    ],
)
async def test_invalid_options_fail_during_provider_construction(
    provider_type, options
):
    with pytest.raises(ValueError, match="websocket_connection_options"):
        provider = provider_type(
            api_key="test",
            model="test",
            extra_body={"websocket_connection_options": options},
        )
        await provider.close()


def _sent(client):
    """The options of a socket without the way of this computer to the service."""
    options = dict(client.connect_kwargs["websocket_connection_options"])
    assert options.pop("proxy") is None and options.pop("ssl").check_hostname
    del options["create_connection"]
    return options


CHOSEN = {
    "max_size": 2 * 1024 * 1024,
    "max_queue": 1,
    "write_limit": 8192,
    "open_timeout": 15,
    "ping_interval": 7.5,
    "ping_timeout": 90,
    "close_timeout": 2,
    "compression": "deflate",
}
NO_LIMITS = dict.fromkeys(CHOSEN.keys() - {"write_limit"})
DEFAULT = {"max_size": None, "compression": "deflate"}


@pytest.mark.parametrize(
    ("options", "timeout", "used"),
    [
        (None, {}, {**DEFAULT, "open_timeout": 20.0, "ping_timeout": 300.0}),
        (
            {"ping_timeout": None},
            {"timeout": 37},
            {**DEFAULT, "open_timeout": 20.0, "ping_timeout": None},
        ),
        (CHOSEN, {"timeout": 37}, CHOSEN),
        (NO_LIMITS, {"timeout": 37}, NO_LIMITS),
    ],
)
async def test_what_is_set_goes_before_the_time_limit_of_the_provider(
    provider_type, options, timeout, used
):
    given = dict(options) if options else options
    provider = provider_type(
        api_key="test",
        model="test",
        websocket_mode=True,
        extra_body={"websocket_connection_options": given},
        **timeout,
    )
    client, _ = over_ws(provider, [completed()], [completed()])
    await turn(provider)
    assert _sent(client) == used
    # Neither the socket nor whoever gave the settings can change them later.
    client.connect_kwargs["websocket_connection_options"]["max_size"] = 1
    if given:
        given["max_size"] = False
    await turn(provider.with_model("other"))
    assert _sent(client) == used


async def test_the_largest_event_reaches_the_real_sdk(provider_type):
    asked = []

    async def respond(socket):
        asked.append(await socket.recv())
        event = {"type": "response.output_text.delta", "delta": "x" * 513}
        await socket.send(json.dumps(event))
        await socket.wait_closed()

    async with serve(respond, "127.0.0.1", 0) as server:
        port = server.sockets[0].getsockname()[1]
        provider = provider_type(
            api_key="test",
            model="test",
            base_url=f"http://127.0.0.1:{port}/v1",
            websocket_mode=True,
            extra_body={"websocket_connection_options": {"max_size": 512}},
        )
        try:
            with pytest.raises(ResponsesWSError, match="1009"):
                await turn(provider)
        finally:
            await provider.close()
    assert len(asked) == 1
