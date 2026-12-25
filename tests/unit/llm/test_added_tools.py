"""Tools that a message brings, in the shape and place each provider takes them."""

import json

import httpx2
import pytest

from kohakuterrarium.llm.anthropic.provider import AnthropicProvider
from kohakuterrarium.llm.base import ToolSchema
from kohakuterrarium.llm.codex.format import to_responses_input
from kohakuterrarium.llm.message import ADDED_TOOLS_KEY
from kohakuterrarium.llm.openai.provider import OpenAIProvider
from kohakuterrarium.llm.recovery.errors import RetryPolicy
from tests.helpers.models.anthropic_stream import ANSWER, anthropic_provider

pytestmark = pytest.mark.real_llm_provider

SCHEMA = {"type": "object", "properties": {"zone": {"type": "string"}}}
CLOCK = {"name": "clock", "description": "Tell the time.", "parameters": SCHEMA}
CALL = {
    "id": "c1",
    "type": "function",
    "function": {"name": "read", "arguments": "{}"},
}
# The tool arrives behind the results of a running turn, which then goes on.
MESSAGES = [
    {"role": "system", "content": "sys"},
    {"role": "user", "content": "hi"},
    {"role": "assistant", "content": "", "tool_calls": [CALL]},
    {"role": "tool", "tool_call_id": "c1", "content": "text"},
    {"role": "user", "content": "[new tool]", ADDED_TOOLS_KEY: [CLOCK]},
    {"role": "assistant", "content": "fine"},
    {"role": "user", "content": "go"},
]


def test_anthropic_reads_it_in_a_system_message_behind_the_users_turn():
    provider = AnthropicProvider(api_key="k", model="claude-opus-5-6")
    request = provider._build_create_kwargs(MESSAGES, stream=True)
    roles = [message["role"] for message in request["messages"]]
    at = roles.index("system")
    # Only behind a user's message, and before the answer or at the end.
    assert roles[at - 1] == "user" and roles[at + 1] == "assistant"
    assert roles.count("system") == 1 and at > roles.index("assistant")
    definition = {
        "name": "clock",
        "description": "Tell the time.",
        "input_schema": SCHEMA,
    }
    assert request["messages"][at]["content"] == [
        {
            "type": "tool_addition",
            "tool": {"type": "tool_definition", "definition": definition},
        }
    ]
    assert "inline-tools-2026-09-15" in request["extra_headers"]["anthropic-beta"]
    assert ADDED_TOOLS_KEY not in str(request)


def test_responses_reads_it_as_an_item_at_its_place():
    items = to_responses_input(MESSAGES[1:])
    kinds = [item.get("type") for item in items]
    at = kinds.index("additional_tools")
    assert "new tool" in str(items[at - 1]) and "fine" in str(items[at + 1])
    assert items[at]["role"] == "developer"
    (tool,) = items[at]["tools"]
    assert (tool["type"], tool["name"], tool["parameters"]) == (
        "function",
        "clock",
        SCHEMA,
    )


@pytest.mark.parametrize(
    ("model", "base_url", "takes"),
    [
        ("claude-opus-5-6", None, True),
        ("claude-opus-4-8", None, True),
        ("claude-sonnet-5-5", None, True),
        ("claude-opus-4-7", None, False),
        ("claude-sonnet-5", None, False),
        ("claude-opus-5-6", "https://api.minimax.io/anthropic", False),
    ],
)
def test_which_anthropic_models_take_it(model, base_url, takes):
    given = {"base_url": base_url} if base_url else {}
    provider = AnthropicProvider(api_key="k", model=model, **given)
    assert provider.takes_added_tools() is takes


@pytest.mark.parametrize(
    ("model", "options", "takes"),
    [
        ("gpt-5.4", {"websocket_mode": True}, True),
        ("gpt-6", {"websocket_mode": True}, True),
        ("gpt-5.2", {"websocket_mode": True}, False),
        ("gpt-5.4", {}, False),
        ("gpt-5.4", {"websocket_mode": True, "base_url": "https://x.test/v1"}, False),
    ],
)
def test_which_openai_connections_take_it(model, options, takes):
    provider = OpenAIProvider(api_key="k", model=model, **options)
    assert provider.takes_added_tools() is takes


READ = ToolSchema(name="read", description="Read a file.")


def _names(request: dict) -> list[str]:
    return [tool["name"] for tool in request["tools"]]


def _refuse(_request, body: dict) -> str | None:
    refused = "tool_addition" in json.dumps(body["messages"])
    return "Input tag 'tool_addition' is not known" if refused else None


async def _ask(provider, messages=MESSAGES) -> str:
    return "".join([text async for text in provider.chat(messages, tools=[READ])])


async def test_a_provider_that_refuses_it_gets_the_tool_in_the_list():
    """The user sees the answer, no error, and the refused form is not tried again."""
    model, requests = "claude-opus-9-1", []
    provider = anthropic_provider(model, requests, refuse=_refuse)
    assert await _ask(provider) == ANSWER
    refused, taken = requests
    assert _names(refused) == ["read"] and _names(taken) == ["read", "clock"]
    assert not provider.takes_added_tools()

    # Another conversation with this model does not ask again.
    other = anthropic_provider(model, requests, refuse=_refuse)
    assert await _ask(other) == ANSWER
    assert len(requests) == 3 and requests[2] == taken
    assert anthropic_provider("claude-opus-9-2").takes_added_tools()


@pytest.mark.parametrize(
    ("model", "said"),
    [
        ("claude-opus-9-4", "Your credit balance is too low to access the API."),
        ("claude-opus-9-5", "You have reached your specified API usage limits."),
        ("claude-opus-9-6", "invalid x-api-key"),
        ("claude-opus-9-7", "The request was flagged by our usage policy."),
    ],
)
async def test_a_refusal_with_another_reason_says_nothing_about_them(model, said):
    """It is told at once, and added tools stay on when the account is in order again."""
    requests, provider = [], None
    provider = anthropic_provider(model, requests, refuse=lambda *_: said)
    with pytest.raises(Exception, match=said[:20]):
        await _ask(provider)
    assert len(requests) == 1 and provider.takes_added_tools()


async def test_an_outage_says_nothing_about_added_tools():
    requests, breaks = [], [True]

    def broken_once(_request, _body):
        if breaks.pop() if breaks else False:
            raise httpx2.ConnectError("no route")

    provider = anthropic_provider(
        "claude-opus-9-3",
        requests,
        refuse=broken_once,
        max_retries=0,
        retry_policy=RetryPolicy(max_retries=1, base_delay=0),
    )
    assert await _ask(provider) == ANSWER
    assert [_names(request) for request in requests] == [["read"], ["read"]]
    assert provider.takes_added_tools()
