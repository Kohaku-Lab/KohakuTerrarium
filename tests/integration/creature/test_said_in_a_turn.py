"""Integration test for what a creature said in a turn, wherever it is read as a whole.

A creature speaks, uses a tool and speaks again. Its caller, a chat, the creature that
its output is wired to and the saved session each read the words of that turn.
"""

import json
from contextlib import aclosing

import pytest

from kohakuterrarium import SessionReader, TextChunk, TurnEnded
from kohakuterrarium import tool as kt_tool
from kohakuterrarium.core.config.types import AgentConfig, InputConfig, OutputConfig
from kohakuterrarium.core.output_wiring import NOTHING_SAID, OutputWiringEntry
from kohakuterrarium.llm.profiles.api_keys import save_api_key
from kohakuterrarium.llm.profiles.resolve import save_backend, save_profile
from kohakuterrarium.llm.profiles.types import LLMBackend, LLMPreset
from kohakuterrarium.terrarium import Terrarium
from kohakuterrarium.testing.llm import ScriptedLLM
from kohakuterrarium.testing.llm_seam import real_llm_providers
from tests.helpers.models.fake_model_server import Answer, fake_model_server
from tests.helpers.waiting import wait_until

pytestmark = pytest.mark.timeout(60)

SENT, BACK = "Both are sent.", "Both are back."
WHOLE = f"{SENT}\n\n{BACK}"


@kt_tool
async def ask_both() -> str:
    """Ask both."""
    return "asked"


def _config(name: str, folder, **more) -> AgentConfig:
    return AgentConfig(
        name=name,
        agent_path=folder,
        input=InputConfig(type="none"),
        output=OutputConfig(type="none"),
        **more,
    )


async def test_words_around_a_tool_call_are_two_paragraphs_for_everybody(tmp_path):
    sessions = tmp_path / "sessions"
    peer = ScriptedLLM(["Read."])
    with real_llm_providers(), fake_model_server() as server:
        save_backend(
            LLMBackend(name="relay", backend_type="openai", base_url=server.base_url)
        )
        save_api_key("relay", "any")
        save_profile(
            LLMPreset(name="one", provider="relay", model="one", max_context=100_000)
        )
        async with Terrarium(pwd=str(tmp_path), session_dir=str(sessions)) as engine:
            bob = await engine.add_creature(
                _config("bob", tmp_path), creature_id="bob", llm=peer
            )
            alice = await engine.add_creature(
                _config(
                    "alice",
                    tmp_path,
                    llm_profile="relay/one",
                    tool_format="native",
                    output_wiring=[OutputWiringEntry(to="bob")],
                ),
                creature_id="alice",
                graph=bob.graph_id,
            )
            alice.agent.add_tool(ask_both)
            path = engine._session_stores[alice.graph_id].path

            async def bob_reads(count: int) -> str:
                await wait_until(lambda: peer.call_count == count, timeout=20)
                return json.dumps(peer.call_log[-1][-1]["content"])

            def script(last: str) -> None:
                server.script += [Answer(SENT, call=("ask_both", {})), Answer(last)]

            script(BACK)
            assert (await alice.agent.run("ask them")).text == WHOLE
            # The creature it is wired to gets the answer, not the words on the way.
            read = await bob_reads(1)
            assert BACK in read and SENT not in read

            # A stream has the words as the model writes them, the result as a whole.
            script(BACK)
            pieces = []
            async with aclosing(alice.agent.run_stream("ask again")) as events:
                async for event in events:
                    if isinstance(event, TextChunk):
                        pieces.append(event.text)
                    elif isinstance(event, TurnEnded):
                        assert event.result.text == WHOLE
            assert "".join(pieces) == SENT + BACK
            await bob_reads(2)

            # A chat gives nothing but text, so the paragraph is in it.
            script(BACK)
            assert "".join([c async for c in alice.chat("and again")]) == WHOLE
            assert NOTHING_SAID not in await bob_reads(3)

            # An answer without a word reaches the other one as just that.
            script("")
            assert (await alice.agent.run("once more")).text == SENT
            assert NOTHING_SAID in await bob_reads(4)

    with SessionReader(path) as saved:
        said = [turn.assistant_text for turn in saved.turns("alice")]
    assert said == [WHOLE, WHOLE, WHOLE, SENT]
