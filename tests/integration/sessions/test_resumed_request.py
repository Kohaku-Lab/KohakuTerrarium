"""A session goes on after a resume with the request the provider already knows.

Every provider caches the beginning of a request it has seen, as long as the
next one starts with the same bytes. The providers run for real; only the
network is in memory.
"""

import base64
import io
import json
import random
from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx
import httpx2
import pytest
from PIL import Image

import kohakuterrarium as kt
from kohakuterrarium import Terrarium
from kohakuterrarium.core.config.types import (
    AgentConfig,
    InputConfig,
    OutputConfig,
    ToolConfigItem,
)
from kohakuterrarium.llm.anthropic.provider import AnthropicProvider
from kohakuterrarium.llm.codex.provider import CodexOAuthProvider
from kohakuterrarium.llm.message import ImagePart
from kohakuterrarium.llm.openai.provider import OpenAIProvider
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.terrarium.creature.kept_inputs import inject_typed
from tests.helpers.models.anthropic_stream import MESSAGE, stream_body

pytestmark = [pytest.mark.timeout(60), pytest.mark.real_llm_provider]

# The keys of nothing here are in alphabetical order.
ARGUMENTS = {"pattern": "amber", "path": ".", "limit": 5}
Answer = dict[str, Any]


def _events(events: list[dict[str, Any]], *, named: bool = False) -> str:
    return "".join(
        (f"event: {e['type']}\n" if named else "") + f"data: {json.dumps(e)}\n\n"
        for e in events
    )


def _anthropic(answer: Answer) -> str:
    call, text = answer.get("call"), answer.get("text")
    thinking = {"type": "thinking", "thinking": "", "signature": "signed"}
    if call:
        block = {"type": "tool_use", "id": call, "name": "grep", "input": ARGUMENTS}
        content, stop = [thinking, block], "tool_use"
    else:
        content, stop = [thinking, {"type": "text", "text": text}], "end_turn"
    return stream_body({**MESSAGE, "content": content, "stop_reason": stop})


def _openai(answer: Answer) -> str:
    detail = {"type": "reasoning.text", "text": "Hm.", "index": 0, "format": "x"}
    deltas: list[dict[str, Any]] = [
        {"role": "assistant", "content": "", "reasoning_details": [detail]}
    ]
    if call := answer.get("call"):
        function = {"name": "grep", "arguments": json.dumps(ARGUMENTS)}
        row = {"index": 0, "id": call, "type": "function", "function": function}
        deltas.append({"tool_calls": [row]})
    else:
        deltas.append({"content": answer["text"]})
    head = {"id": "c", "object": "chat.completion.chunk", "created": 1, "model": "m"}
    rows = [(delta, None) for delta in deltas]
    rows.append(({}, "tool_calls" if call else "stop"))
    return _events(
        [
            head | {"choices": [{"index": 0, "delta": delta, "finish_reason": end}]}
            for delta, end in rows
        ]
    )


def _message(at: int, phase: str, text: str) -> list[dict[str, Any]]:
    part = {"type": "output_text", "text": text, "annotations": []}
    item = {"type": "message", "id": f"i{at}", "role": "assistant", "phase": phase}
    place = {"output_index": at, "content_index": 0, "item_id": item["id"]}
    ended = {"output_index": at, "item": {**item, "content": [part]}}
    return [
        {"type": "response.output_text.delta", "delta": text, **place},
        {"type": "response.output_item.done", **ended},
    ]


def _responses(answer: Answer) -> str:
    summary = [{"type": "summary_text", "text": "Hm."}]
    thought = {
        "type": "reasoning",
        "id": "rs",
        "summary": summary,
        "encrypted_content": "sealed",
    }
    if call := answer.get("call"):
        item = {
            "type": "function_call",
            "id": "fc",
            "call_id": call,
            "name": "grep",
            "arguments": json.dumps(ARGUMENTS),
        }
        said = []
    else:
        said = _message(1, "commentary", "Looking.")
        *delta, ended = _message(2, "final_answer", answer["text"])
        said, item = [*said, *delta], ended["item"]
    done = {"id": "r", "status": "completed", "output": [thought, item]}
    return _events(
        [
            {"type": "response.output_item.done", "output_index": 0, "item": thought},
            *said,
            {"type": "response.output_item.done", "output_index": 2, "item": item},
            {"type": "response.completed", "response": done},
        ],
        named=True,
    )


class Wire:
    """Answers the requests of one provider in turn and keeps what was asked."""

    def __init__(self, write: Callable[[Answer], str], *answers: Answer) -> None:
        self._write = write
        self._answers = list(answers)
        self.requests: list[dict[str, Any]] = []

    def respond(self, request: Any) -> Any:
        self.requests.append(json.loads(request.content))
        kind = httpx2 if isinstance(request, httpx2.Request) else httpx
        return kind.Response(
            200,
            headers={"content-type": "text/event-stream"},
            text=self._write(self._answers.pop(0)),
        )


async def _provider(name: str, wire: Wire) -> Any:
    match name:
        case "anthropic":
            provider = AnthropicProvider(api_key="k", model="claude-test")
            web = httpx2.AsyncClient(transport=httpx2.MockTransport(wire.respond))
        case "openai":
            provider = OpenAIProvider(api_key="k", model="m")
            web = httpx.AsyncClient(transport=httpx.MockTransport(wire.respond))
        case "responses":
            provider = CodexOAuthProvider(
                model="m",
                api_key="k",
                base_url="https://api.openai.com/v1",
                extra_body={"responses_reasoning_replay": True},
            )
            await provider.ensure_authenticated()
            web = httpx.AsyncClient(transport=httpx.MockTransport(wire.respond))
    provider._client = provider._client.with_options(http_client=web)
    return provider


WRITERS = {"anthropic": _anthropic, "openai": _openai, "responses": _responses}


def _split(request: dict[str, Any]) -> tuple[list[Any], str]:
    """The messages of ``request``, and all that comes before them as text.

    Marks that move with the end of the conversation are left out.
    """
    rows = request.pop("messages", None) or request.pop("input")
    if rows[0]["role"] == "system":
        request["system"] = rows.pop(0)
    for row in rows:
        for block in row.get("content") or []:
            if isinstance(block, dict):
                block.pop("cache_control", None)
    return rows, json.dumps(request, indent=1)


@pytest.mark.parametrize("source", ["conversation", "events"])
@pytest.mark.parametrize("name", list(WRITERS))
async def test_a_resumed_session_sends_the_same_beginning(
    tmp_path: Path, name: str, source: str
):
    folder = tmp_path / "work"
    folder.mkdir()
    (folder / "stones.txt").write_text("amber\nopal\n", encoding="utf-8")
    config = AgentConfig(
        name="watcher",
        system_prompt="Answer briefly.",
        tool_format="native",
        agent_path=tmp_path,
        input=InputConfig(type="none"),
        output=OutputConfig(type="none"),
        tools=[ToolConfigItem(name="grep")],
    )
    wire = Wire(WRITERS[name], {"call": "c1"}, {"text": "Nothing."}, {"text": "Yes."})
    engine = Terrarium(session_dir=str(tmp_path / "sessions"))
    creature = await engine.add_creature(
        config, llm=await _provider(name, wire), pwd=str(folder)
    )
    await creature.agent.run("Which stones are here?")
    await creature.agent.run("Sure?")
    await engine.shutdown()

    [saved] = (tmp_path / "sessions").glob("*.kohakutr")
    if source == "events":
        # As in the copy a host keeps of a worker's session.
        store = SessionStore(saved)
        del store.conversation["watcher"]
        store.close(update_status=False)
    later = Wire(WRITERS[name], {"text": "Bye."})
    engine = await Terrarium.resume(str(saved), llm=await _provider(name, later))
    [creature] = engine.list_creatures()
    await creature.agent.run("Thanks.")
    await engine.shutdown()

    before, head = _split(wire.requests[-1])
    after, head_after = _split(later.requests[-1])
    assert "stones.txt" in json.dumps(before)
    assert head_after == head
    assert json.dumps(after[: len(before)], indent=1) == json.dumps(before, indent=1)


def _picture(seed: int) -> str:
    noise = random.Random(seed).randbytes(40 * 30 * 3)
    buffer = io.BytesIO()
    Image.frombytes("RGB", (40, 30), noise).save(buffer, format="PNG")
    return base64.b64encode(buffer.getvalue()).decode("ascii")


def _given(text: str, picture: str) -> list[dict[str, Any]]:
    """A message as the web page sends it."""
    url = f"data:image/png;base64,{picture}"
    return [
        {"type": "text", "text": text},
        {"type": "image_url", "image_url": {"url": url, "detail": "low"}},
    ]


def _holds(saved: bytes, picture: str) -> bool:
    """Whether any piece of ``picture`` is in ``saved``, which is cut in pages."""
    pieces = range(100, len(picture) - 60, 400)
    return any(picture[i : i + 60].encode("ascii") in saved for i in pieces)


@pytest.mark.parametrize("name", ["anthropic", "openai"])
async def test_every_given_picture_is_a_file_of_the_session(tmp_path: Path, name: str):
    given = asked, typed, sent, taken, edited = [_picture(i) for i in range(5)]

    @kt.tool(name="grep")
    async def look(pattern: str) -> list:
        """Take a screenshot."""
        await inject_typed(creature, _given("This one too.", typed), "web")
        await creature.agent.inject_input(_given("And this.", sent))
        return ["Here it is:", ImagePart(url=f"data:image/png;base64,{taken}")]

    config = AgentConfig(
        name="watcher",
        system_prompt="Answer briefly.",
        tool_format="native",
        agent_path=tmp_path,
        input=InputConfig(type="none"),
        output=OutputConfig(type="none"),
        tools=[],
    )
    answers = [{"call": "c1"}, {"text": "Three."}, {"text": "Hm."}, {"text": "Red."}]
    wire = Wire(WRITERS[name], *answers)
    sessions = tmp_path / "sessions"
    engine = Terrarium(session_dir=str(sessions))
    creature = await engine.add_creature(
        config, llm=await _provider(name, wire), tools=[look]
    )
    agent = creature.agent
    await agent.run(_given("What is this?", asked))
    await agent.run("And this?")
    last = agent.controller.conversation.find_last_user_index()
    assert await agent.edit_and_rerun(last, _given("And this one?", edited))
    await engine.shutdown()

    before, _ = _split(wire.requests[-1])
    shown = json.dumps(before)
    assert [shown.count(picture) for picture in given] == [1] * 5
    assert "Here it is:" in shown
    [saved] = sessions.glob("*.kohakutr")
    kept = b"".join(p.read_bytes() for p in sessions.iterdir() if p.is_file())
    assert not any(_holds(kept, picture) for picture in given)
    files = {
        base64.b64encode(path.read_bytes()).decode("ascii")
        for path in sessions.rglob("*.png")
    }
    assert files == set(given)

    later = Wire(WRITERS[name], {"text": "Bye."})
    engine = await Terrarium.resume(str(saved), llm=await _provider(name, later))
    [creature] = engine.list_creatures()
    await creature.agent.run("Thanks.")
    await engine.shutdown()
    after, _ = _split(later.requests[-1])
    assert json.dumps(after[: len(before)], indent=1) == json.dumps(before, indent=1)
