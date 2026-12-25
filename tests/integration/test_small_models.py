"""Integration test for a model of one's own with little context.

One creature with many tools works a while with each kind of server. Ollama leaves out
old messages without a word, so a request that is too long fails nowhere: the server
tells what it had to leave out.
"""

import shutil
from pathlib import Path

import pytest

from kohakuterrarium.llm.profiles.api_keys import save_api_key
from kohakuterrarium.llm.profiles.resolve import save_backend, save_profile
from kohakuterrarium.llm.profiles.types import LLMBackend, LLMPreset
from kohakuterrarium.llm.senses import senses_of
from kohakuterrarium.session.file_note import (
    CALLS_AS_TEXT,
    FILE_NOTE,
    LITTLE_ROOM,
    REQUEST_CUT,
)
from kohakuterrarium.terrarium import Terrarium
from kohakuterrarium.testing.llm_seam import real_llm_providers
from tests.helpers.fake_model_server import Answer
from tests.helpers.small_server import Seen, small_server

pytestmark = pytest.mark.timeout(180)

CREATURE = Path(__file__).parent.parent / "fixtures" / "creatures" / "budget_ref"
CODE = "4711"
LINE = "def handler_{}(request, context):  # gives back the value of the key\n"


def _in_text(name: str, arguments: str) -> Answer:
    said = f'<tool_call>\n{{"name": "{name}", "arguments": {arguments}}}\n</tool_call>'
    return Answer(f"I will look.\n{said}")


@pytest.mark.parametrize(
    ("kind", "room", "tools", "tells"),
    [
        ("ollama", 4_096, True, True),
        ("ollama", 8_192, True, True),
        ("ollama", 32_768, True, True),
        ("ollama", 8_192, False, True),
        ("llamacpp", 8_192, True, False),
        ("lmstudio", 16_384, True, True),
        ("vllm", 8_192, False, True),
        ("vllm", 200_000, True, True),
    ],
)
async def test_a_creature_works_within_the_context_of(
    tmp_path, kind, room, tools, tells
):
    work, plan = tmp_path / "work", []
    work.mkdir()
    rows = [LINE.format(number) for number in range(1_500)]
    (work / "big.py").write_text("".join(rows), "utf-8")

    def model(seen: Seen) -> Answer:
        if "You are summarizing" in seen.text:
            known = CODE if CODE in seen.text else "nothing"
            return Answer(f"### Key Facts\nThe code is {known}\n")
        return plan.pop(0) if plan else Answer("Done.")

    def call(name: str, arguments: str) -> Answer:
        if not tools:
            return _in_text(name, arguments)
        return Answer(raw_calls=((f"call_{len(server.seen)}", name, arguments),))

    creature = tmp_path / "creature"
    shutil.copytree(CREATURE, creature)
    config = (creature / "config.yaml").read_text("utf-8")
    config = config.replace("controller:", "controller:\n  llm: own/small", 1)
    (creature / "config.yaml").write_text(config, "utf-8")

    with (
        real_llm_providers(),
        small_server(kind, room, model, calls_tools=tools, tells=tells) as server,
    ):
        save_backend(LLMBackend("own", "openai", base_url=server.base_url))
        save_api_key("own", "any")
        preset = LLMPreset("small", model=server.name, provider="own")
        preset.max_context = 256_000
        save_profile(preset)

        async def turn(host, text: str, *answers: Answer) -> list[Seen]:
            plan[:], begun = answers, len(server.seen)
            result = await host.run(text, timeout=60)
            await host.agent.wait_until_settled()
            assert result.status == "ok", result.error
            # LM Studio loads a model with a question of one letter.
            seen = [s for s in server.seen[begun:] if len(s.text) > 1]
            asked = [s for s in seen if "You are summarizing" not in s.text]
            assert "tool_call>" not in result.text
            return asked

        async with Terrarium(session_dir=str(tmp_path / "s")) as engine:
            host = await engine.add_creature(str(creature), pwd=str(work))
            first = (await turn(host, f"The code is {CODE}."))[0]
            # What has no room is named, and all of it is there when there is room.
            assert ("critic" in first.text) or ("critic" in first.names)
            if room >= 100_000:
                assert "critic" in first.names and "## More tools" not in first.text
            for number in range(6):
                at = number * 40
                read = call("read", f'{{"path": "big.py", "offset": {at + 1}}}')
                asked = await turn(host, f"read {number}", read, Answer("Read."))
                # The model reads what it called for before a summary takes its place.
                assert f"handler_{at}(" in asked[-1].text

            # A sub-agent works within the same context.
            task = '{"task": "Look at big.py.", "run_in_background": false}'
            look = call("read", '{"path": "big.py", "offset": 1001}')
            critic = Answer("It is fine.")
            asked = await turn(host, "check", call("critic", task), look, critic)
            assert any("handler_1000(" in one.text for one in asked)

            # A server throws away the call of a tool that the request does not have.
            wanted = Answer(reasoning="I will use the drive_create tool.")
            asked = await turn(host, "goal", wanted, Answer("It is set."))
            assert not tools or "drive_create" in asked[-1].names

            asked = await turn(host, "criticise", call("info", '{"name": "critic"}'))
            if tools:
                assert "critic" in asked[-1].names
            else:
                assert not asked[-1].names and '"name": "critic"' in asked[-1].text
            assert CODE in asked[-1].text
            store = host.agent.session_store
            saved, name = store.path, host.agent.config.name
            events = store.get_events(name)
            senses = senses_of(host.agent.llm)
            hears = kind == "llamacpp" and tells
            assert (senses.pictures, senses.sound) == (not hears, hears)
            notes = {e["kind"]: e for e in events if e["type"] == FILE_NOTE}
            # What the displays measure the conversation against.
            told = [e for e in events if e["type"] == "activity:session_info"]
            assert told[-1]["max_context"] == room
            lost = [seen.lost for seen in server.seen]

            if kind == "ollama":
                # One message that no context has room for is not cut without a word.
                await turn(host, "word " * room)
                [cut] = [
                    e for e in store.get_events(name) if e.get("kind") == REQUEST_CUT
                ]
                assert cut["room"] == room < cut["size"]

        async with await Terrarium.resume(str(saved), pwd=str(work)) as engine:
            again = await turn(engine.list_creatures()[0], "And now?")
            assert CODE in again[0].text
            assert again[0].names == asked[-1].names

    assert not any(lost) and REQUEST_CUT not in notes
    # Only one that tells nothing has to refuse, once in each session, and one
    # that takes no tools and does not say so before.
    assert len(server.refused) == (not tells) + (not tools and kind != "ollama")
    assert (CALLS_AS_TEXT in notes) == (not tools)
    assert (LITTLE_ROOM in notes) == (tells and room < 32_000)
    if LITTLE_ROOM in notes:
        assert notes[LITTLE_ROOM]["room"] == room
