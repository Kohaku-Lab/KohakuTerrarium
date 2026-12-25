"""Integration test for services that are OpenAI-compatible each in its own way.

One creature lives a day with each of them: calls, a sub-agent, a picture, a full
context, a stop. What a service refuses, KT may ask it only once.
"""

import asyncio
import json
import threading
from collections import Counter

import pytest
import yaml

from kohakuterrarium import tool as kt_tool
from kohakuterrarium.llm.message import ImagePart, TextPart
from kohakuterrarium.llm.profiles.api_keys import save_api_key
from kohakuterrarium.llm.profiles.resolve import save_backend, save_profile
from kohakuterrarium.llm.profiles.types import LLMBackend, LLMPreset
from kohakuterrarium.terrarium import Terrarium
from kohakuterrarium.testing.llm_seam import real_llm_providers
from tests.helpers.models.fake_model_server import Answer, fake_model_server
from tests.helpers.models.model_manners import MANNERS, THOUGHT
from tests.helpers.waiting import wait_until

pytestmark = pytest.mark.timeout(120)

PICTURE = (
    "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR4"
    "2mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="
)


def _words(message: dict) -> str:
    """The text of a message, thinking among it left out."""
    content = message.get("content") or ""
    if isinstance(content, str):
        return content
    return " ".join(p.get("text", "") for p in content if p["type"] == "text")


@pytest.mark.parametrize("name", MANNERS)
async def test_a_creature_gets_along_with(tmp_path, name):
    manner, ran = MANNERS[name], []

    @kt_tool
    async def echo(msg: str) -> str:
        """Say it again."""
        ran.append(msg)
        return f"echo:{msg}"

    def calls(*words: str) -> Answer:
        return Answer(
            raw_calls=tuple(
                (f"call_{word}", "echo", json.dumps({"msg": word})) for word in words
            )
        )

    config = {
        "name": "alice",
        "system_prompt": "You are alice.",
        "controller": {"llm": "theirs/one", "tool_format": "native"},
        "subagents": ["explore"],
        "input": {"type": "none"},
        "output": {"type": "none"},
    }
    (tmp_path / "config.yaml").write_text(yaml.safe_dump(config), "utf-8")
    with real_llm_providers(), fake_model_server() as server:
        server.behave(manner)
        save_backend(
            LLMBackend(name="theirs", backend_type="openai", base_url=server.base_url)
        )
        save_api_key("theirs", "any")
        save_profile(
            LLMPreset(
                name="one",
                provider="theirs",
                model="one-model",
                max_context=200_000,
                max_output=65_536,
                temperature=0.5,
            )
        )
        async with Terrarium() as engine:
            creature = await engine.add_creature(str(tmp_path), pwd=str(tmp_path))
            agent = creature.agent
            agent.add_tool(echo)

            async def turn(content, *answers: Answer) -> list[dict]:
                """Drive one turn to its end; the messages of its last request."""
                server.script += answers
                result = await agent.run(content, timeout=60)
                assert result.status == "ok" and not server.script
                assert THOUGHT not in result.text and "think>" not in result.text
                assert result.text.endswith(answers[-1].text)
                return server.chats[-1]["messages"]

            # Several calls at once, and what they gave reaches the model.
            sent = await turn("first", calls("A", "B"), calls("C"), Answer("all said"))
            assert sorted(ran) == ["A", "B", "C"]
            results = [m["content"] for m in sent if m["role"] == "tool"]
            assert results == ["echo:A", "echo:B", "echo:C"]
            sent = await turn("second", Answer("fine"))
            assert any("all said" in _words(m) for m in sent)

            # A sub-agent has a conversation of its own with the same service.
            task = ("explore", {"task": "look around", "run_in_background": False})
            sent = await turn(
                "third",
                Answer(call=task),
                Answer("found the garden"),
                Answer("so I heard"),
            )
            assert any("found the garden" in _words(m) for m in sent)

            # A picture arrives, or the conversation goes on without it.
            picture = [TextPart(text="see this"), ImagePart(url=PICTURE)]
            sent = await turn(picture, Answer("seen"))
            assert any("see this" in _words(m) for m in sent)
            shown = [
                p for m in sent if isinstance(m["content"], list) for p in m["content"]
            ]
            assert any(p["type"] == "image_url" for p in shown) is manner.sees

            # Its own words for a context that is full make room, then it goes on.
            status, body = manner.too_long
            sent = await turn(
                "fifth",
                Answer(status=status, body=body),
                Answer("Alice said A, B and C."),
                Answer("with room again"),
            )
            assert any("Alice said A, B and C." in _words(m) for m in sent)

            # Stopped while the service thinks.
            server.hold, before = threading.Event(), len(server.chats)
            stopped = asyncio.create_task(agent.run("sixth", raise_on_error=False))
            await wait_until(lambda: len(server.chats) > before, timeout=20)
            agent.interrupt()
            assert (await stopped).status == "interrupted"
            server.hold.set()
            server.hold = None
            sent = await turn("seventh", Answer("still here"))
            assert any("sixth" in _words(m) for m in sent)

        asked_again = [said for said, n in Counter(server.refused).items() if n > 1]
        assert asked_again == []
