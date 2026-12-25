"""What a person gives a creature: it goes where its session goes, and no further.

A person shows a creature pictures and files. The session is forked, joined with another,
parted again, mirrored and exported; each result alone still has them. A
message taken back before its turn leaves nothing that nothing else shows.
"""

import asyncio
import base64
import json
import random
import shutil
from io import BytesIO
from pathlib import Path

import pytest
from PIL import Image

from kohakuterrarium.core.config.types import (
    AgentConfig,
    InputConfig,
    OutputConfig,
    ToolConfigItem,
)
from kohakuterrarium.core.given import unseen
from kohakuterrarium.llm.media import sounds
from kohakuterrarium.llm.openai.provider import OpenAIProvider
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.records.artifacts import artifacts_folder
from kohakuterrarium.studio.node.attach import chat
from kohakuterrarium.studio.node.attach.input_ops import put_back
from kohakuterrarium.studio.persistence.viewer.export import build_export
from kohakuterrarium.studio.sessions import lifecycle
from kohakuterrarium.terrarium import Terrarium
from kohakuterrarium.terrarium.creature.authority import CommandAuthority
from kohakuterrarium.terrarium.creature.kept_inputs import drop_unsent
from kohakuterrarium.terrarium.service.service import LocalTerrariumService
from kohakuterrarium.testing.llm import ScriptedLLM, ScriptEntry
from kohakuterrarium.testing.llm_seam import real_llm_providers
from tests.helpers.fake_model_server import Answer, fake_model_server
from tests.helpers.host_and_worker import host_and_worker
from tests.helpers.waiting import wait_until

pytestmark = pytest.mark.timeout(120)


def _config(name: str) -> AgentConfig:
    quiet = {"input": InputConfig(type="none"), "output": OutputConfig(type="none")}
    return AgentConfig(name=name, tool_format="bracket", **quiet)


def _picture(seed: int) -> str:
    noise = random.Random(seed).randbytes(20 * 20 * 3)
    buffer = BytesIO()
    Image.frombytes("RGB", (20, 20), noise).save(buffer, format="PNG")
    return base64.b64encode(buffer.getvalue()).decode("ascii")


def _given(text: str, picture: str, name: str = "plan.png") -> list[dict]:
    url = f"data:image/png;base64,{picture}"
    part = {"type": "image_url", "image_url": {"url": url}}
    return [{"type": "text", "text": text}, {**part, "meta": {"source_name": name}}]


def _file(said: str, name: str = "list.txt") -> dict:
    data = base64.b64encode(said.encode()).decode("ascii")
    return {"type": "file", "file": {"name": name, "data_base64": data}}


def _asked(llm: ScriptedLLM, call: int) -> str:
    """The first message of the user as the model got it in ``call``."""
    asked = [one for one in llm.call_log[call] if one["role"] == "user"]
    return json.dumps(asked[0])


def _alone(session: Path, folder: Path) -> Path:
    """A copy of ``session`` and its files in a ``folder`` that has nothing else."""
    folder.mkdir()
    shutil.copy2(session, folder / session.name)
    shutil.copytree(artifacts_folder(session), artifacts_folder(folder / session.name))
    return folder / session.name


def _export(session: Path, kind: str) -> str:
    store = SessionStore.open_readonly(session)
    try:
        return build_export(store, "s", kind, None)[1]
    finally:
        store.close(update_status=False)


async def _sees(session: Path, name: str) -> str:
    """What the model of creature ``name`` gets when ``session`` goes on."""
    llm = ScriptedLLM(["Yes."])
    async with await Terrarium.resume(str(session), llm=llm) as engine:
        [creature] = [c for c in engine.list_creatures() if c.name == name]
        await creature.agent.run("Still there?")
    return json.dumps(llm.last_messages)


async def test_a_given_picture_is_in_every_copy_of_its_session(tmp_path):
    picture, sessions = _picture(1), tmp_path / "sessions"
    async with Terrarium(session_dir=str(sessions)) as engine:
        asked = await engine.add_creature(
            _config("asked"), llm=ScriptedLLM(["A plan.", "Yes."])
        )
        other = await engine.add_creature(_config("other"), llm=ScriptedLLM(["Hello."]))
        here = tmp_path / "here.txt"
        here.write_text("as it was then")
        place = {"type": "file", "file": {"name": "here.txt", "path": str(here)}}
        given = [*_given("What is this?", picture), _file("a list of birds"), place]
        await asked.agent.run(given)
        here.write_text("changed since")
        await other.agent.run("Hello.")
        store = asked.agent.session_store
        await store.run(store.checkpoint)
        last = store.get_events("asked")[-1]["event_id"]
        forked = sessions / "forked.kohakutr"
        store.fork(str(forked), at_event_id=last).close()
        await engine.connect(asked, other, channel="team")
        joined = Path(asked.agent.session_store.path)
        await asked.agent.session_store.run(asked.agent.session_store.checkpoint)
        together = _alone(joined, tmp_path / "together")
        await engine.disconnect(asked, other)
        parted = Path(asked.agent.session_store.path)
    alone = _alone(parted, tmp_path / "parted")
    for copy in (_alone(forked, tmp_path / "fork"), together, alone):
        seen = await _sees(copy, "asked")
        assert picture in seen and "a list of birds" in seen
        assert "as it was then" in seen and "changed since" not in seen, copy
    # An export has no folder beside it.
    assert picture in _export(alone, "html") and picture in _export(alone, "jsonl")
    listed = base64.b64encode(b"a list of birds").decode("ascii")
    assert listed in _export(alone, "html") and listed in _export(alone, "jsonl")
    named = "What is this? [image: plan.png] [file: list.txt] [file: here.txt]"
    assert named in _export(alone, "md")


async def test_the_model_gets_the_same_of_a_file_in_every_turn(tmp_path):
    """What it gets may not change, or the provider reads the whole talk anew."""
    llm = ScriptedLLM(["Birds.", "Yes.", "Yes.", "Yes."])
    async with Terrarium(session_dir=str(tmp_path / "sessions")) as engine:
        one = await engine.add_creature(_config("asked"), llm=llm)
        here = tmp_path / "here.txt"
        here.write_text("as it was then")
        place = {"type": "file", "file": {"name": "here.txt", "path": str(here)}}
        said = _given("What are these?", _picture(1))
        await one.agent.run([*said, _file("a list of birds"), place])
        here.write_text("changed since")
        await one.agent.run("And now?")
        await one.agent.session_store.run(one.agent.session_store.checkpoint)
        session = Path(one.agent.session_store.path)
    async with await Terrarium.resume(str(session), llm=llm) as engine:
        [creature] = engine.list_creatures()
        await creature.agent.run("Still?")
    first, *later = (_asked(llm, call) for call in range(3))
    assert "a list of birds" in first and "as it was then" in first
    [picture] = (tmp_path / "sessions").rglob("given_copies/*/plan.png")
    assert json.dumps(str(picture))[1:-1] in first, "it may work on the picture"
    assert later == [first, first]


async def test_what_a_creature_changes_is_its_own_copy(tmp_path):
    """The chat, a repeated turn and a second giving have what the user gave."""
    llm, picture = ScriptedLLM(["Yes."] * 3), _picture(1)

    def places(call: int) -> list[Path]:
        said = [one for one in llm.call_log[call] if one["role"] == "user"][-1]
        told = (part.get("text", "") for part in said["content"])
        return [Path(one.split("\nPath: ")[1]) for one in told if "\nPath: " in one]

    async with Terrarium(session_dir=str(tmp_path / "sessions")) as engine:
        one = await engine.add_creature(_config("asked"), llm=llm)
        given = [*_given("Work on these.", picture), _file("a list of birds")]
        await one.agent.run(given)
        for place in places(0):
            place.write_bytes(b"changed by the creature")
        await one.agent.run([_file("a list of birds")])
        [again] = places(1)
        assert again.read_text() == "a list of birds"
        assert "a list of birds" in json.dumps(llm.call_log[1][-1])
        await one.agent.regenerate_last_response()
        await one.agent.wait_until_settled()
        events = one.agent.session_store.get_events("asked")
        content = next(e for e in events if e["type"] == "user_input")["content"]
        kept = Path(one.agent.session_store.artifacts_dir)
    addresses = content[1]["image_url"]["url"], content[2]["file"]["path"]
    files = [kept / one.split("/artifacts/")[1] for one in addresses]
    assert files[0].read_bytes() == base64.b64decode(picture)
    assert files[1].read_text() == "a list of birds"
    assert places(2) == [again], "a repeated turn says the same"


async def test_a_fork_works_on_a_copy_of_its_own(tmp_path):
    """Its model is told the place in the session it comes from, as before the fork."""
    llm, sessions = ScriptedLLM(["Yes."]), tmp_path / "sessions"
    config, work = _config("asked"), tmp_path / "work"
    work.mkdir()
    config.pwd_guard = "block"
    config.tools = [ToolConfigItem(name=name) for name in ("read", "write", "bash")]
    async with Terrarium(session_dir=str(sessions)) as engine:
        one = await engine.add_creature(config, llm=llm, pwd=str(work))
        await one.agent.run([{"type": "text", "text": "Work on it."}, _file("birds")])
        store = one.agent.session_store
        await store.run(store.checkpoint)
        [told] = (Path(store.artifacts_dir) / "given_copies").rglob("list.txt")
        last = store.get_events("asked")[-1]["event_id"]
        child = sessions / "again.kohakutr"
        store.fork(str(child), at_event_id=last).close()
    calls = [
        f"[/read]\n@@path={told}\n[read/]",
        f"[/write]\n@@path={told.as_posix()}\nfish\n[write/]",
        f"[/bash]\n@@command=echo ' and more' >> '{told.as_posix()}'\n[bash/]",
    ]
    llm = ScriptedLLM([ScriptEntry(one) for one in (*calls, "Done.")])
    async with await Terrarium.resume(str(child), llm=llm) as engine:
        [again] = engine.list_creatures()
        await again.agent.run("Go on.")
        own = Path(again.agent.session_store.artifacts_dir)
    assert json.dumps(str(told))[1:-1] in json.dumps(llm.call_log[0])
    assert told.read_text() == "birds"
    [changed] = (own / "given_copies").rglob("list.txt")
    assert changed.read_text().split() == ["fish", "and", "more"]


async def test_a_model_that_hears_gets_a_sound_until_its_service_refuses(
    tmp_path, monkeypatch
):
    monkeypatch.setattr(sounds, "hears_sounds", lambda model: model == "hears")
    song = {"name": "song.mp3", "data_base64": base64.b64encode(b"la la").decode()}
    refusal = {"message": "This model does not support audio input.", "code": 400}
    with real_llm_providers(), fake_model_server() as server:

        def model(name: str) -> OpenAIProvider:
            return OpenAIProvider(api_key="k", base_url=server.base_url, model=name)

        async with Terrarium(session_dir=str(tmp_path / "sessions")) as engine:
            one = await engine.add_creature(_config("asked"), llm=model("hears"))
            await one.agent.run([{"type": "file", "file": song}])
            hearing = one.agent.llm
            one.agent.llm = one.agent.controller.llm = model("deaf")
            await one.agent.run("And now?")
            one.agent.llm = one.agent.controller.llm = hearing
            server.script += [Answer(status=400, error=refusal), Answer("Silence.")]
            await one.agent.run("Listen again.")
            await one.agent.run("Go on.")
            notes = [
                event
                for event in one.agent.session_store.get_events("asked")
                if event["type"] == "file_note"
            ]
    said = [
        next(m for m in chat["messages"] if m["role"] == "user")["content"]
        for chat in server.chats
        if "You title chat sessions" not in json.dumps(chat)
    ]
    heard = {"data": song["data_base64"], "format": "mp3"}
    [sound] = [part for part in said[0] if part["type"] == "input_audio"]
    assert sound == {"type": "input_audio", "input_audio": heard}
    assert "input_audio" not in json.dumps(said[1])
    assert "not played to you" in json.dumps(said[1])
    refused, after, later = said[2:]
    assert sound in refused and sound not in after and sound not in later
    assert "song.mp3" in json.dumps(later), "its place is still there"
    assert [note["sound"] for note in notes] == [True]


async def test_a_model_that_sees_no_pictures_is_told_where_they_are(
    tmp_path, monkeypatch
):
    picture = _picture(1)
    monkeypatch.setattr(unseen, "sees_pictures", lambda model: model != "blind")
    seeing, blind = ScriptedLLM(["Yes.", "Yes."]), ScriptedLLM(["No."])
    seeing.model, blind.model = "seeing", "blind"
    async with Terrarium(session_dir=str(tmp_path / "sessions")) as engine:
        one = await engine.add_creature(_config("asked"), llm=seeing)
        await one.agent.run([*_given("What is this?", picture), _file("a list")])
        one.agent.llm = one.agent.controller.llm = blind
        await one.agent.run("And now?")
        one.agent.llm = one.agent.controller.llm = seeing
        await one.agent.run("And with your eyes?")
    asked = [m for m in blind.last_messages if m["role"] == "user"][0]["content"]
    assert {part["type"] for part in asked} == {"text"}
    told = json.dumps(asked)
    [place] = (tmp_path / "sessions").rglob("given_copies/*/plan.png")
    assert json.dumps(str(place))[1:-1] in told and "a list" in told
    assert picture in _asked(seeing, 1), "a model that sees gets it again"


class Answers:
    """The end of a page's connection that keeps what comes."""

    def __init__(self) -> None:
        self.frames: list[dict] = []

    def put_nowait(self, frame: dict) -> None:
        self.frames.append(frame)

    def of(self, input_id: str) -> list[dict]:
        acks = [one for one in self.frames if one.get("type") == "input_cancel_ack"]
        return [one for one in acks if one["event_id"] == input_id]


class HeldLLM(ScriptedLLM):
    """Writes nothing from the second call on until ``go`` is set."""

    def __init__(self) -> None:
        super().__init__(["A plan.", "Yes.", "Yes.", "Yes."])
        self.go = asyncio.Event()

    async def chat(self, messages, **kwargs):
        if self.call_count:
            await self.go.wait()
        async for chunk in super().chat(messages, **kwargs):
            yield chunk


async def test_a_side_conversation_leaves_the_given_files_to_the_creature(tmp_path):
    class Forks(ScriptedLLM):
        def fork(self):
            return ScriptedLLM(["It is about birds."])

    llm = Forks(["Birds."])
    work = tmp_path / "work"
    work.mkdir()
    config = _config("asked")
    config.pwd_guard, config.tools = "block", [ToolConfigItem(name="read")]
    async with Terrarium(session_dir=str(tmp_path / "sessions")) as engine:
        one = await engine.add_creature(config, llm=llm, pwd=str(work))
        await one.agent.run([*_given("What are these?", _picture(1)), _file("birds")])
        side = await one.agent.subagent_manager.start_side("What is it about?")
        ended = await asyncio.wait_for(one.agent.subagent_manager.get_task(side), 20)
        assert ended.output == "It is about birds."
        [listed] = (tmp_path / "sessions").rglob("given_copies/*/list.txt")
        call = f"[/read]\n@@path={listed}\n[read/]"
        llm.script += [ScriptEntry(call), ScriptEntry("Done.")]
        await one.agent.run("Read it again.")
        assert "birds" in json.dumps(llm.last_messages[-1])


async def test_a_message_taken_back_takes_its_picture_along(tmp_path):
    shown, once, twice, changed, unsent, shared = map(_picture, range(6))
    async with Terrarium(session_dir=str(tmp_path / "sessions")) as engine:
        service = LocalTerrariumService(engine)
        asked = await engine.add_creature(_config("asked"), llm=HeldLLM())
        other = await engine.add_creature(
            _config("other"), llm=HeldLLM(), graph=asked.graph_id
        )
        page = chat.ChatConnection(
            service,
            answers := Answers(),
            asked,
            session_id=asked.graph_id,
            called="asked",
            authority=CommandAuthority(),
        )
        page.open()
        store = asked.agent.session_store
        turns = []

        def waits(creature, count: int):
            waiting = creature.agent.waiting_events
            return creature.agent.is_processing and len(waiting) == count

        def files() -> set[str]:
            folder = artifacts_folder(Path(store.path))
            return {one.read_text() for one in folder.rglob("*.txt")}

        def pictures() -> set[str]:
            files = artifacts_folder(Path(store.path)).rglob("*.png")
            return {base64.b64encode(p.read_bytes()).decode("ascii") for p in files}

        async def left() -> set[str]:
            """The pictures beside the session after what was asked for is done."""
            await asyncio.sleep(0)
            await store.run(lambda: None)
            return pictures()

        await asked.agent.run(_given("What is this?", shown))
        await other.agent.run("Hello.")
        for creature in (asked, other):
            turns.append(asyncio.create_task(creature.agent.run("Look closely.")))
            await wait_until(lambda: waits(creature, 0))
        # While the model writes, the person sends more, and a program does too.
        sent = [
            ("p1", once, "plan.png"),
            ("p2", twice, "plan.png"),
            ("p3", twice, "the same.png"),
            ("p4", shown, "plan.png"),
            ("p5", changed, "plan.png"),
            ("p6", shared, "plan.png"),
        ]
        for input_id, picture, name in sent:
            content = [*_given(input_id, picture, name), _file(input_id)]
            page.handle({"type": "input", "content": content, "event_id": input_id})
        await wait_until(lambda: waits(asked, len(sent)))
        turns.append(asyncio.create_task(other.agent.run(_given("And this?", shared))))
        await wait_until(lambda: waits(other, 1))
        everything = {shown, once, twice, changed, shared}
        assert await left() == everything

        def take_back(input_id: str, **more) -> None:
            page.handle({"type": "input_cancel", "event_id": input_id, **more})

        # A page that was loaded again does not know what the message said.
        take_back("p1", give_back=True)
        await wait_until(lambda: answers.of("p1"))
        [answer] = answers.of("p1")
        assert answer["status"] == "cancelled"
        kinds = [part["type"] for part in answer["content"]]
        assert kinds == ["text", "image_url", "file"]
        assert answer["content"][2]["file"]["path"].endswith("/list.txt")
        assert once in answer["content"][1]["image_url"]["url"]
        await wait_until(lambda: once not in pictures())
        assert await left() == everything - {once}
        take_back("p2")
        assert await left() == everything - {once}, "p3 has the same picture"
        take_back("p3")
        assert await left() == {shown, changed, shared}
        take_back("p4")
        assert await left() == {shown, changed, shared}, "the chat shows it"
        page.handle({"type": "input_edit", "event_id": "p5", "content": "Never mind."})
        assert await left() == {shown, shared}
        take_back("p6")
        assert await left() == {shown, shared}, "the other creature has yet to see it"
        assert files() == set()

        # One that a restart left unsent, and the person does not want any more.
        entry = {"id": "u1", "content": _given("Later.", unsent)}
        put_back(asked, [{**entry, "boot_id": "before", "ts": 1.0}], send=False)
        assert await left() == {shown, shared, unsent}
        assert drop_unsent(asked, "u1")
        assert await left() == {shown, shared}

        for creature in (asked, other):
            creature.agent.llm.go.set()
        await asyncio.gather(*turns)
        await page.close()
        assert shared in json.dumps(other.agent.llm.last_messages)
        assert shared not in json.dumps(asked.agent.llm.last_messages)


async def test_the_copy_at_the_server_has_the_picture(tmp_path, monkeypatch):
    picture = _picture(1)
    async with host_and_worker(tmp_path, monkeypatch) as one:
        there = await lifecycle.start_creature(
            one.service, config=_config("far"), on_node="w1"
        )
        far = one.engine.get_creature(there.creatures[0]["creature_id"])
        await far.agent.run([*_given("What is this?", picture), _file("a list")])
        copy = one.sessions / "mirror" / f"{there.session_id}.artifacts"
        for name in ("plan.png", "list.txt"):
            await wait_until(lambda name=name: any(copy.rglob(name)))
        await lifecycle.stop_session(one.service, there.session_id)
    [mirrored] = (one.sessions / "mirror").glob("*.kohakutr")
    alone = _alone(mirrored, tmp_path / "alone")
    assert picture in _export(alone, "html")
    seen = await _sees(alone, "far")
    assert picture in seen and "a list" in seen
