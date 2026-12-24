"""The files of given pictures: they go where their session goes, and no further.

A person shows a creature pictures. The session is forked, joined with another,
parted again, mirrored and exported; each result alone still has the picture. A
message taken back before its turn leaves no picture that nothing else shows.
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

from kohakuterrarium.core.config.types import AgentConfig, InputConfig, OutputConfig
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
from kohakuterrarium.testing.llm import ScriptedLLM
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
        await asked.agent.run(_given("What is this?", picture))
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
    assert picture in await _sees(_alone(forked, tmp_path / "fork"), "asked")
    assert picture in await _sees(together, "asked")
    alone = _alone(parted, tmp_path / "parted")
    # An export has no folder beside it.
    assert picture in _export(alone, "html") and picture in _export(alone, "jsonl")
    assert "What is this? [image: plan.png]" in _export(alone, "md")
    assert picture in await _sees(alone, "asked")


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
            content = _given(input_id, picture, name)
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
        assert [part["type"] for part in answer["content"]] == ["text", "image_url"]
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
        await far.agent.run(_given("What is this?", picture))
        copy = one.sessions / "mirror" / f"{there.session_id}.artifacts"
        await wait_until(lambda: any(copy.rglob("plan.png")))
        await lifecycle.stop_session(one.service, there.session_id)
    [mirrored] = (one.sessions / "mirror").glob("*.kohakutr")
    alone = _alone(mirrored, tmp_path / "alone")
    assert picture in _export(alone, "html")
    assert picture in await _sees(alone, "far")
