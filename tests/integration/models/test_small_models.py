"""Integration test for a model of one's own with little context.

One creature with many tools works a while with each kind of server. Ollama leaves out
old messages without a word, so a request that is too long fails nowhere: the server
tells what it had to leave out.
"""

import base64
import io
import json
import re
import shutil
from pathlib import Path

import pytest
from PIL import Image

from kohakuterrarium.llm.profiles.api_keys import save_api_key
from kohakuterrarium.llm.profiles.resolve import save_backend, save_profile
from kohakuterrarium.llm.profiles.types import LLMBackend, LLMPreset
from kohakuterrarium.llm.message import FilePart, ImagePart, TextPart
from kohakuterrarium.llm.senses import senses_of
from kohakuterrarium.core.conversation.file_note import (
    CALLS_AS_TEXT,
    FILE_NOTE,
    LITTLE_ROOM,
    LONG_MESSAGE,
    REQUEST_CUT,
)
from kohakuterrarium.terrarium import Terrarium
from kohakuterrarium.testing.llm_seam import real_llm_providers
from tests.helpers.models.fake_model_server import Answer
from tests.helpers.models.recordings import film, tone
from tests.helpers.models.small_server import (
    Seen,
    media_tokens,
    small_server,
    tokens_of,
)
from kohakuterrarium.llm import served

pytestmark = pytest.mark.timeout(180)


@pytest.fixture(autouse=True)
def patient(monkeypatch):
    """The server is asked for its context for as long as a slow computer needs."""
    monkeypatch.setattr(served, "_ANSWER_S", 30.0)


CREATURE = Path(__file__).parents[2] / "fixtures" / "creatures" / "budget_ref"
CODE = "4711"
PLACE = r"All of it is in (\S+): read it in parts from line (\d+)"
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
        answer = plan.pop(0) if plan else Answer("Done.")
        return answer(seen) if callable(answer) else answer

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

            # One message that is longer than the context is told of, and nothing of it
            # is lost: the model gets its ends and reads the middle in a file.
            words = [f"word{number}" for number in range(room // 2)]

            def reads(seen: Seen) -> Answer:
                path, line = re.search(PLACE, seen.text).groups()
                return call("read", json.dumps({"path": path, "offset": int(line)}))

            long = await turn(host, " ".join(words), reads, Answer("Read."))
            assert words[-1] in long[0].text and words[room // 4] not in long[0].text
            shown = re.findall(r"word\d+(?= )", re.split(PLACE, long[0].text)[0])
            assert words[words.index(shown[-1]) + 2] in long[-1].text.split()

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
            begun = [e.get("kind") or e["type"] for e in events]
            begun = begun[begun.index(LONG_MESSAGE) :]
            assert "tool_call" in begun[: begun.index("user_message")]
            # What the displays measure the conversation against.
            told = [e for e in events if e["type"] == "activity:session_info"]
            assert told[-1]["max_context"] == room
            lost = [seen.lost for seen in server.seen]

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
    assert notes[LONG_MESSAGE]["room"] == room < notes[LONG_MESSAGE]["size"]
    if LITTLE_ROOM in notes:
        assert notes[LITTLE_ROOM]["room"] == room


async def test_what_no_context_has_room_for_is_told(tmp_path):
    creature = tmp_path / "creature"
    creature.mkdir()
    prompt = "Be kind to everybody who asks. " * 1_500
    config = f"name: kind\ncontroller: {{llm: own/small}}\nsystem_prompt: {prompt}\n"
    (creature / "config.yaml").write_text(config, "utf-8")
    with (
        real_llm_providers(),
        small_server("ollama", 4_096, lambda seen: Answer("Hello.")) as server,
    ):
        save_backend(LLMBackend("own", "openai", base_url=server.base_url))
        save_api_key("own", "any")
        save_profile(LLMPreset("small", model=server.name, provider="own"))
        async with Terrarium(session_dir=str(tmp_path / "s")) as engine:
            host = await engine.add_creature(str(creature), pwd=str(tmp_path))
            await host.run("Hi.", timeout=60)
            events = host.agent.session_store.get_events(host.agent.config.name)
    [note] = [e for e in events if e.get("kind") == REQUEST_CUT]
    assert note["room"] == 4_096 < note["size"]


async def test_a_long_message_is_cut_once_the_server_has_told_its_context(tmp_path):
    """The context is known only from the refusal of the request with the message."""
    creature = tmp_path / "creature"
    creature.mkdir()
    config = "name: kind\ncontroller: {llm: own/small}\nsystem_prompt: Be kind.\n"
    (creature / "config.yaml").write_text(config, "utf-8")
    words = " ".join(f"word{number}" for number in range(12_000))

    def model(seen: Seen) -> Answer:
        is_summary = "You are summarizing" in seen.text
        return Answer("### Key Facts\nNone\n" if is_summary else "Read.")

    with (
        real_llm_providers(),
        small_server("llamacpp", 8_192, model, tells=False) as server,
    ):
        save_backend(LLMBackend("own", "openai", base_url=server.base_url))
        save_api_key("own", "any")
        preset = LLMPreset("small", model=server.name, provider="own")
        preset.max_context = 256_000
        save_profile(preset)
        async with Terrarium(session_dir=str(tmp_path / "s")) as engine:
            host = await engine.add_creature(str(creature), pwd=str(tmp_path))
            await host.run("One note. " * 400, timeout=60)
            await host.run("Another one. " * 300, timeout=60)
            assert not server.refused
            told = await host.run(words, timeout=60)
            events = host.agent.session_store.get_events(host.agent.config.name)
    assert told.text == "Read." and len(server.refused) == 1
    [note] = [e for e in events if e.get("kind") == LONG_MESSAGE]
    assert note["room"] == 8_192 < note["size"]
    path, _ = re.search(PLACE, server.seen[-1].text).groups()
    assert Path(path).read_text("utf-8").replace("\n", "") == words


def _pdf(path: Path, pages: int) -> None:
    pymupdf = pytest.importorskip("pymupdf")
    made = pymupdf.open()
    for number in range(pages):
        rows = [f"page {number + 1} row {row} {'of words ' * 6}" for row in range(40)]
        made.new_page().insert_text((72, 72), "\n".join(rows))
    made.save(path)


def _photo(name: str) -> ImagePart:
    raw = io.BytesIO()
    Image.new("RGB", (64, 48)).save(raw, "PNG")
    url = "data:image/png;base64," + base64.b64encode(raw.getvalue()).decode("ascii")
    return ImagePart(url=url, source_name=name)


@pytest.mark.parametrize("tells", [True, False])
async def test_files_that_are_given_leave_room_for_the_rest(tmp_path, tells):
    """A sound of ten minutes alone takes more than the whole context.

    The same files are whole again for a model that has room for them.
    """
    pytest.importorskip("av")
    room, plan = 16_384, []
    (tmp_path / "talk.wav").write_bytes(tone(600))
    film(tmp_path / "walk.mp4", 30)
    _pdf(tmp_path / "book.pdf", 15)
    (tmp_path / "log.txt").write_text("one more line of a log\n" * 4_000, "utf-8")
    creature = tmp_path / "creature"
    creature.mkdir()
    (creature / "config.yaml").write_text(
        "name: kind\ncontroller: {llm: own/small, tool_format: native}\n"
        "system_prompt: Be kind.\ntools: [read]\n",
        "utf-8",
    )

    def model(seen: Seen) -> Answer:
        if "You are summarizing" in seen.text:
            return Answer("### Key Facts\nNone\n")
        return plan.pop(0) if plan else Answer("Done.")

    def size(message: dict) -> int:
        said = [one.get("text") or "" for one in message["content"]]
        return media_tokens(message) + sum(map(tokens_of, said))

    with (
        real_llm_providers(),
        small_server("llamacpp", room, model, tells=tells) as server,
        small_server("vllm", 200_000, model, name="large") as roomy,
    ):
        for name, one in (("own", server), ("big", roomy)):
            save_backend(LLMBackend(name, "openai", base_url=one.base_url))
            save_api_key(name, "any")
            preset = LLMPreset("small", model=one.name, provider=name)
            preset.max_context, preset.takes = 200_000, ["image", "audio"]
            save_profile(preset)
        async with Terrarium(session_dir=str(tmp_path / "s")) as engine:
            host = await engine.add_creature(str(creature), pwd=str(tmp_path))

            async def give(*given, script=()) -> dict:
                """Give files; the last request, in which they are the newest."""
                plan[:] = script
                await host.run([TextPart("Look."), *given], timeout=60)
                return server.seen[-1].messages[-1]

            def file(name: str) -> FilePart:
                return FilePart(name=name, path=str(tmp_path / name))

            heard = await give(file("talk.wav"))
            assert 0 < media_tokens(heard) <= size(heard) < room // 2
            # What was sent stays, or the server reads the whole talk anew.
            await host.run("And?", timeout=60)
            assert heard in server.seen[-1].messages

            # The words that come with a part of it say where the next one begins.
            text = "\n".join(one.get("text", "") for one in heard["content"])
            on = {
                "path": "talk.wav",
                "offset": int(re.search(r"offset=(\d+)", text)[1]),
            }
            calls = Answer(raw_calls=(("call_1", "read", json.dumps(on)),))
            more = await give(script=(calls, Answer("Heard.")))
            assert 0 < media_tokens(more) <= size(more) < room // 2

            several = [_photo(f"{number}.png") for number in range(12)]
            for given in (
                [file("walk.mp4")],
                [file("book.pdf")],
                [file("log.txt")],
                several,
                [file("talk.wav"), file("book.pdf"), file("log.txt"), *several],
            ):
                got = await give(*given)
                assert room // 16 < size(got) < room // 2, given
            names = "\n".join(one.get("text", "") for one in got["content"])
            assert all(one.source_name in names for one in several)
            assert len(server.refused) == (not tells)

            host.agent.switch_model("big/small")
            await host.run("Again?", timeout=60)
            [last] = [m for m in roomy.seen[-1].messages if "11.png" in json.dumps(m)]
            assert media_tokens(last) >= 12 * 800 + 600 * 32
