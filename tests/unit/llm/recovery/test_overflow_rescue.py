"""A prompt that is too long: the host shortens it first, only then a tool round goes."""

import json

import httpx
import pytest

from kohakuterrarium.llm.openai.provider import OpenAIProvider
from tests.helpers.models.chat_answers import answer, attach_transport

pytestmark = pytest.mark.real_llm_provider


def _tool_round(call_id, name):
    call = {
        "id": call_id,
        "type": "function",
        "function": {"name": name, "arguments": "{}"},
    }
    return [
        {"role": "assistant", "content": "", "tool_calls": [call]},
        {"role": "tool", "content": f"result of {name}", "tool_call_id": call_id},
    ]


SUMMARY = {"role": "assistant", "content": "[summary]"}
LONG = [
    {"role": "system", "content": "s"},
    {"role": "user", "content": "q"},
    *_tool_round("t1", "x"),
]
SHORT = [{"role": "system", "content": "s"}, SUMMARY]
STILL_LONG = [SUMMARY, *_tool_round("t2", "y")]


def _contents(messages):
    return [message.get("content") or "" for message in messages]


@pytest.mark.parametrize("streaming", [True, False])
@pytest.mark.parametrize(
    ("rescued", "refusals", "sent_after"),
    [
        pytest.param(SHORT, 1, [_contents(SHORT)], id="the summary is enough"),
        pytest.param(
            STILL_LONG,
            2,
            [_contents(STILL_LONG), ["[summary]", "`y`"]],
            id="the summary is still too long",
        ),
        # A compaction that was given up returns what it was given.
        pytest.param(LONG, 1, [["s", "q", "`x`"]], id="nothing got shorter"),
        pytest.param(None, 1, [["s", "q", "`x`"]], id="no summary"),
    ],
)
async def test_a_summary_comes_before_dropping_what_a_tool_said(
    streaming, rescued, refusals, sent_after
):
    sent, rescues = [], []

    def respond(request):
        body = json.loads(request.content)
        sent.append(_contents(body["messages"]))
        if len(sent) <= refusals:
            refusal = {"error": {"message": "context_length_exceeded", "code": 400}}
            return httpx.Response(400, json=refusal)
        return answer(body.get("stream", False), content="ok")

    async def rescue():
        rescues.append(True)
        return rescued and list(rescued)

    async with OpenAIProvider(api_key="k", model="m") as provider:
        await attach_transport(provider, respond)
        provider._overflow_rescue = rescue
        said = [text async for text in provider.chat(list(LONG), stream=streaming)]
    assert "".join(said) == "ok"
    assert rescues == [True]
    assert sent[0] == _contents(LONG)
    dropped = [
        [
            words[-3:] if words.startswith("[tool-result truncated]") else words
            for words in contents
        ]
        for contents in sent[1:]
    ]
    assert dropped == sent_after
