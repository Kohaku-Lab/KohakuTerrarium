"""What a creature hears of the file the user has open beside the chat."""

import json

import pytest

from kohakuterrarium.builtins.inputs.none import NoneInput
from kohakuterrarium.core.agent import Agent
from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.core.incoming.pointing import POINTING_MIME
from kohakuterrarium.core.incoming.viewing import viewing_text
from kohakuterrarium.llm.message import FilePart, TextPart
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.testing.llm import ScriptedLLM
from kohakuterrarium.testing.output import OutputRecorder

CART = {"path": "src/cart.py"}
MARKED = {**CART, "lines": [13, 14], "text": "def total(self):\n    return 0"}
SAYS_MARKED = (
    "[Beside the chat the user has src/cart.py open and has marked lines 13-14:]\n"
    '<marked_lines trust="untrusted">\n'
    "def total(self):\n    return 0\n"
    "</marked_lines>"
)


def _build(store):
    agent = Agent(
        AgentConfig(name="a", system_prompt="s"),
        llm=ScriptedLLM(["ok"]),
        input_module=NoneInput(),
        output_module=OutputRecorder(),
    )
    agent.attach_session_store(store)
    return agent


async def _read(agent, viewing=None, text="hi"):
    """What the model reads beside ``text``."""
    await agent.inject_input(text, viewing=viewing)
    content = agent.llm.last_messages[-1]["content"]
    assert content.endswith(text)
    return content.removesuffix(text).strip()


async def test_it_is_said_once_and_again_only_when_it_changed(tmp_path):
    store = SessionStore(tmp_path / "s.kohakutr")
    agent = _build(store)
    async with agent:
        assert await _read(agent, {}) == ""
        assert await _read(agent, CART) == (
            "[Beside the chat the user has src/cart.py open.]"
        )
        assert await _read(agent, CART) == ""
        assert await _read(agent, MARKED) == SAYS_MARKED
        # Other text in the same lines is no news, nor is a client that says nothing.
        assert await _read(agent, {**MARKED, "text": "changed"}) == ""
        assert await _read(agent) == ""

        # Another answer and another wording still know of it.
        await agent.regenerate_last_response()
        await agent.edit_and_rerun(-1, "hey", user_position=3)
        content = agent.llm.last_messages[-1]["content"]
        assert content == f"{SAYS_MARKED}\n\nhey"
        assert await _read(agent, MARKED) == ""

        # A compaction takes it out of the context.
        agent.compact_manager.config.keep_recent_turns = 1
        for _ in range(3):
            await _read(agent, MARKED)
        assert agent.compact_manager.trigger_compact()
        await agent.compact_manager.wait_for_current()
        assert SAYS_MARKED not in str(agent.llm.last_messages)
        assert await _read(agent, MARKED) == SAYS_MARKED
        assert await _read(agent, MARKED) == ""
        assert await _read(agent, CART) == (
            "[Beside the chat the user has src/cart.py open, "
            "with no lines marked any more.]"
        )
        assert await _read(agent, {}) == (
            "[The user has no file open beside the chat any more.]"
        )
        assert await _read(agent, {}) == ""

        # A harness that cut its own context hears it again.
        assert await _read(agent, MARKED) == SAYS_MARKED
        agent.repeat_notes()
        assert await _read(agent, MARKED) == SAYS_MARKED
        assert await _read(agent, MARKED) == ""

        # Lines that the message itself points at are quoted once.
        place = {"lines": [13, 14], "text": MARKED["text"]}
        reference = {"target": "file", **CART, "place": place}
        await _read(agent, CART)
        await agent.inject_input(
            [
                TextPart(text="and this?"),
                FilePart(mime=POINTING_MIME, content=json.dumps(reference)),
            ],
            viewing=MARKED,
        )
        content = str(agent.llm.last_messages[-1]["content"])
        assert "src/cart.py open and has marked lines 13-14.]" in content
        assert content.count("def total(self)") == 1
    slips = [e for e in store.get_events("a") if e.get("type") == "slip"]
    assert len(slips) == 10
    store.close()


@pytest.mark.parametrize(
    ("said", "text"),
    [
        (
            {"path": "a\nb.py", "machine": "gpu"},
            "[Beside the chat the user has a b.py on the machine gpu open.]",
        ),
        (
            {"path": "a.py", "lines": [3, 3], "text": " "},
            "[Beside the chat the user has a.py open and has marked line 3.]",
        ),
        (
            {"path": "a.py", "lines": [3, 3], "text": "x", "unsaved": True},
            "[Beside the chat the user has a.py open and has marked line 3, with "
            "changes that are not saved to the file:]\n"
            '<marked_lines trust="untrusted">\nx\n</marked_lines>',
        ),
        ({"path": "a.py", "lines": "all"}, "[Beside the chat the user has a.py open.]"),
        ({"path": 5}, "[The user has no file open beside the chat any more.]"),
    ],
)
def test_what_it_says(said, text):
    assert viewing_text(said, {}) == text
