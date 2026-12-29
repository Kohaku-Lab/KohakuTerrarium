"""Integration test for ``kohakuterrarium.computer``: a creature works at a computer.

A real :class:`Terrarium` with a saved session runs a creature from an on-disk
config that says nothing about computers. The user chooses a place in the
settings, the creature works there through the default ``computer`` plugin, and
the user watches and takes over through the node stream behind the panel. The
LLM and the place are the seams; ``tests/helpers/computer/fake_computer.py`` is a
computer made of plain values.
"""

import asyncio
import json
from itertools import pairwise

import pytest

from kohakuterrarium.computer.desks import delete_desks_of, desks_of
from kohakuterrarium.computer.places import known
from kohakuterrarium.computer.places.protocol import READY, Words
from kohakuterrarium.computer.settings import save_settings
from kohakuterrarium.computer.steps import beside, run
from kohakuterrarium.core.conversation.old_pictures import (
    BLOCK,
    LEFT_OUT,
    LOOKS_KEPT,
    SCREEN_SOURCE,
)
from kohakuterrarium.llm.base import NativeToolCall
from kohakuterrarium.studio.node import operations
from kohakuterrarium.terrarium import Terrarium
from kohakuterrarium.terrarium.creature.naming import rename_creature
from kohakuterrarium.terrarium.service.service import LocalTerrariumService
from kohakuterrarium.testing.llm import ScriptedLLM
from kohakuterrarium.testing.llm_seam import LLMSeam, patch_factories
from tests.helpers.computer.fake_android import fake_android_place, use_fake_android
from tests.helpers.computer.fake_computer import FakePlace
from tests.helpers.models.recordings import desk_sound

LIMIT_S = 90.0
CONFIG = """\
name: painter
system_prompt_file: system.md
controller:
  model: scripted
  tool_format: native
input:
  type: none
output:
  type: stdout
"""


class Painter(ScriptedLLM):
    """Answers with the queued lists of tool calls, then with a closing word."""

    def __init__(self) -> None:
        super().__init__(["Done."])
        self.queue: list[list[tuple[str, dict]]] = []
        self.last_tool_calls: list[NativeToolCall] = []
        self.offered: set[str] = set()

    async def chat(self, messages, **kwargs):
        self.call_log.append(self._normalize_messages(messages))
        self.offered = {tool.name for tool in kwargs.get("tools") or []}
        calls = self.queue.pop(0) if self.queue else []
        self.last_tool_calls = [
            NativeToolCall(f"c{len(self.call_log)}_{n}", name, json.dumps(args))
            for n, (name, args) in enumerate(calls)
        ]
        yield "" if calls else "Done."

    def results(self) -> list[tuple[str, int]]:
        """Text and number of pictures of every tool result in the last request."""
        found = []
        for message in self.call_log[-1]:
            if message["role"] != "tool":
                continue
            parts = message["content"]
            if isinstance(parts, str):
                found.append((parts, 0))
                continue
            texts = [part["text"] for part in parts if part["type"] == "text"]
            found.append(
                ("\n".join(texts), sum(p["type"] == "image_url" for p in parts))
            )
        return found


def _pictures(message: dict) -> list[dict]:
    content = message["content"]
    parts = content if isinstance(content, list) else []
    return [part for part in parts if part["type"] == "image_url"]


class TestComputerIntegration:
    @pytest.mark.timeout(240)
    async def test_a_creature_works_and_the_user_takes_over(
        self, tmp_path, monkeypatch
    ):
        """no place, no tools → the user chooses one → look → a list with a dialog →
        a recording of what a key plays, whole and cut off → a stop, and the second list of
        that answer not done → clicks on read words, one
        that stands there twice, a repeat, an interrupt in the middle of one → the user takes over,
        the call waits and says so, the user draws and gives back → an old point is
        refused → the engine stops and the desk stays → a resumed session finds it."""
        monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path / "home"))
        monkeypatch.setattr(run, "SETTLE_STILL_MS", 1.0)
        place = FakePlace("desk.one")
        monkeypatch.setitem(known._PLACES, place.id, place)
        operations.load()
        folder, work = tmp_path / "creature", tmp_path / "work"
        folder.mkdir()
        work.mkdir()
        (folder / "config.yaml").write_text(CONFIG)
        (folder / "system.md").write_text("You paint.\n")

        llm = Painter()
        engine = Terrarium(session_dir=str(tmp_path / "sessions"))
        creature = await engine.add_creature(str(folder), llm=llm, pwd=str(work))
        agent, seen = creature.agent, []
        notify = agent.output_router.notify_activity

        def watch(kind, detail, metadata=None, **kwargs):
            if kind == "tool_waiting":
                seen.append(metadata)
            return notify(kind, detail, metadata=metadata, **kwargs)

        monkeypatch.setattr(agent.output_router, "notify_activity", watch)

        async def turn(*answers) -> list[tuple[str, int]]:
            before = len(llm.results()) if llm.call_log else 0
            llm.queue = list(answers)
            result = await asyncio.wait_for(agent.run("go on"), LIMIT_S)
            assert result.ok, result.error
            return llm.results()[before:]

        # Without a chosen place the creature has nothing to do with computers.
        await turn()
        assert not {"computer_do", "computer_look"} & llm.offered
        assert "## Computer" not in llm.call_log[-1][0]["content"]

        # Choosing a place is all it takes, for the creature that runs already.
        save_settings({"places": [place.id]})
        ((text, pictures),) = await turn([("computer_look", {})])
        assert {"computer_do", "computer_look"} <= llm.offered
        assert "## Computer" in llm.call_log[-1][0]["content"]
        assert "Screen 400x300." in text and pictures == 1
        (desk,) = place.asked.values()
        assert (desk.creature, desk.folder) == ("painter", work)

        # One call carries a whole piece of work, through a dialog it expects.
        def press(desktop, step):
            if step["keys"] == "ctrl+s":
                desktop.open_window("Save as")
            elif step["keys"] == "enter":
                desktop.windows.clear()
                desktop.files.add("/work/heart.png")

        place.desktop.on["key"] = press
        place.desktop.on["drag"] = lambda desktop, step: desktop.paint(
            (40, 40, 90, 90), "orange"
        )
        ((text, pictures),) = await turn(
            [
                (
                    "computer_do",
                    {
                        "steps": [
                            {"do": "drag", "path": [[40, 40], [90, 90], [40, 90]]},
                            {"do": "check", "that": {"changed": True}},
                            {"do": "picture", "region": [30, 30, 80, 80]},
                            {"do": "key", "keys": "ctrl+s"},
                            {"do": "wait", "until": {"window": "save as"}},
                            {"do": "type", "text": "heart.png"},
                            {"do": "key", "keys": "enter"},
                            {"do": "wait", "until": {"file": "/work/heart.png"}},
                        ]
                    },
                )
            ]
        )
        assert text.startswith("8 steps done in") and pictures == 2
        assert place.desktop.kinds() == ["drag", "key", "type", "key"]

        # A model that does not hear gets how long and loud it is, and its spectrogram;
        # a list that stops gives what there is by then.
        place.desktop.plays = desk_sound
        listen = {"do": "listen", "seconds": 2}
        play = [listen, {"do": "key", "keys": "space"}]
        ((text, pictures),) = await turn([("computer_do", {"steps": play})])
        assert text.startswith("2 steps done") and pictures == 2
        assert "2.00 s" in text and "LUFS" in text
        assert place.desktop.kinds()[-1] == "key"
        place.desktop.plays_on = True
        vain = {"do": "check", "that": {"window": "Export"}, "timeout": 0.05}
        ((text, pictures),) = await turn([("computer_do", {"steps": [listen, vain]})])
        assert text.startswith("Stopped at step 2") and pictures == 2
        assert "1.00 s" in text
        (kept,) = (tmp_path / "sessions").glob("**/given_files")
        assert len(list(kept.iterdir())) == 2

        # The first list stops, so the second, written without knowing, is not done.
        place.desktop.steps.clear()
        stopping = [{"do": "check", "that": {"window": "Export"}, "timeout": 0.05}]
        first, second = await turn(
            [
                ("computer_do", {"steps": stopping}),
                ("computer_do", {"steps": [{"do": "key", "keys": "enter"}]}),
            ]
        )
        assert first[0].startswith("Stopped at step 1") and first[1] == 1
        assert "nothing was done" in second[0]
        assert place.desktop.steps == []

        # Words are clicked where they are read; twice the same word clicks nothing.
        def close(desktop, step):
            desktop.words = [
                w for w in desktop.words if w.center != (step["x"], step["y"])
            ]

        place.desktop.on["click"] = close
        place.desktop.words = [
            Words("Close", 300, 10, 40, 10),
            Words("Close", 100, 200, 40, 10),
            Words("Tip 1 of 3", 10, 60, 80, 10),
        ]
        on_close = {"do": "click", "text": "close"}
        ((text, pictures),) = await turn([("computer_do", {"steps": [on_close]})])
        assert "2 times: 1. (320, 15); 2. (120, 205)" in text and pictures == 1
        assert place.desktop.steps == []
        until = {"text_gone": "Close"}
        every = {"do": "repeat", "steps": [{**on_close, "nth": 1}], "until": until}
        ((text, _),) = await turn([("computer_do", {"steps": [every]})])
        assert "1 repeat: held after round 2" in text
        assert [step["x"] for step in place.desktop.steps] == [320, 120]

        # A repeat ends after its rounds and says so; an interrupt ends it before.
        again = {"do": "repeat", "steps": [{"do": "key", "keys": "down"}]}
        vain = {**again, "times": 3, "until": {"text": "Tip 9"}}
        ((text, _),) = await turn([("computer_do", {"steps": [vain]})])
        assert "still not so after 3 rounds; text read: Tip 1 of 3" in text
        place.desktop.steps.clear()
        llm.queue = [[("computer_do", {"steps": [{**again, "times": 5000}]})]]
        running = asyncio.create_task(agent.run("go on"))
        async with asyncio.timeout(LIMIT_S):
            while len(place.desktop.steps) < 3:
                await asyncio.sleep(0.01)
        released = place.desktop.let_go
        agent.interrupt()
        result = await asyncio.wait_for(running, LIMIT_S)
        assert result.status == "interrupted" and place.desktop.let_go > released
        done = len(place.desktop.steps)
        await asyncio.sleep(0.2)
        assert len(place.desktop.steps) == done < 5000
        place.desktop.steps.clear()
        place.desktop.on.pop("click")
        await turn()

        # The user looks on, takes over in the middle of a call, and gives back.
        service = LocalTerrariumService(engine)
        stream = await service.node_stream(
            "attach.screen",
            {"creature_id": creature.creature_id},
            creature=creature.creature_id,
        )

        async def until(test):
            async with asyncio.timeout(LIMIT_S):
                async for frame in stream:
                    if test(frame):
                        return frame
            raise AssertionError("the stream ended")

        assert creature.get_status()["screens"] == [place.id]
        # They unmute the desk, hear what plays, and mute it.
        await stream.send({"type": "sound", "on": True})
        assert any((await until(lambda frame: frame["type"] == "sound"))["pcm"])
        await stream.send({"type": "sound", "on": False})
        click = {"do": "click", "x": 300, "y": 20}
        await stream.send({"type": "input", "step": click})
        await until(lambda frame: frame.get("in_passing"))
        assert place.desktop.steps == [click]
        place.desktop.steps.clear()

        await stream.send({"type": "take"})
        await until(
            lambda frame: frame.get("holder") == "user" and not frame["in_passing"]
        )
        working = asyncio.create_task(turn([("computer_look", {})]))
        await until(lambda frame: frame.get("waiting"))
        (waits,) = seen
        assert waits["waiting_for_about"] == "you have the control of the screen"
        assert waits["job_id"].startswith("computer_look")
        assert not working.done()
        stroke = {"do": "drag", "path": [[200, 200], [300, 250]]}
        await stream.send({"type": "input", "step": stroke})
        await stream.send({"type": "give_back"})
        ((text, pictures),) = await working
        assert pictures == 1 and len(place.desktop.steps) == 1
        assert "The user has worked on this screen" in text
        assert seen[-1] == {
            **waits,
            "waiting_for": "",
            "waiting_for_tool": "",
            "waiting_for_about": "",
        }

        # A list written before the user worked is for another screen: one that waited,
        place.desktop.steps.clear()
        await stream.send({"type": "take"})
        await until(lambda frame: frame.get("holder") == "user")
        late = [("computer_do", {"steps": [{"do": "type", "text": "late"}]})]
        scroll = {"do": "scroll", "x": 200, "y": 200, "dy": 1}
        working = asyncio.create_task(turn(late))
        await until(lambda frame: frame.get("waiting"))
        await stream.send({"type": "input", "step": stroke})
        await stream.send({"type": "give_back"})
        ((text, pictures),) = await working
        assert "nothing was done, go on from the screen" in text and pictures == 1
        assert place.desktop.kinds() == ["drag"]
        ((text, _),) = await turn(late)
        assert text.startswith("1 step done")
        # and one that came when they were done, also behind a look of the same answer.
        # Scrolling alone changes nothing.
        for step, done in ((stroke, False), (scroll, True)):
            await stream.send({"type": "take"})
            await stream.send({"type": "input", "step": step})
            await until(lambda frame: frame.get("holder") == "user")
            await stream.send({"type": "give_back"})
            await until(lambda frame: frame.get("holder") == "creature")
            _, (text, _) = await turn([("computer_look", {}), *late])
            assert text.startswith("1 step done") is done
        await stream.aclose()

        # The screen changed at the point the model still believes in.
        place.desktop.paint((180, 180, 260, 260), "black")
        click = [("computer_do", {"steps": [{"do": "click", "x": 220, "y": 220}]})]
        ((text, pictures),) = await turn(click)
        assert "has changed at (220, 220)" in text and pictures == 1
        ((text, _),) = await turn(click)
        assert text.startswith("1 step done")

        # Stopping shuts the desk down and keeps it; a resumed session finds it.
        before = place.desktop
        await engine.shutdown()
        assert place.running == set() and place.desktop is before
        assert all(screen.closed for screen in place.screens)

        (saved,) = (tmp_path / "sessions").glob("*.kohakutr")
        again = Painter()
        later = await Terrarium.resume(str(saved), llm=again, pwd=str(work))
        try:
            (creature,) = later.list_creatures()
            llm, agent = again, creature.agent
            text, pictures = (await turn([("computer_look", {})]))[-1]
            assert pictures == 1 and place.desktop is before

            # After many looks the old pictures leave the requests, seldom and together,
            # so that nearly every request begins like the one before it.
            first = len(llm.call_log)
            await turn(*([("computer_look", {})] for _ in range(2 * BLOCK)))
            requests = [
                [
                    part
                    for message in request
                    for part in _pictures(message)
                    if part["meta"]["source_type"] == SCREEN_SOURCE
                ]
                for request in llm.call_log[first:]
            ]
            assert max(map(len, requests)) <= BLOCK + LOOKS_KEPT
            assert len(requests[-1]) >= LOOKS_KEPT
            again = [now[: len(old)] != old for old, now in pairwise(requests)]
            assert 1 <= sum(again) <= 3
            left = sum(text.count(LEFT_OUT) for text, _ in llm.results())
            assert left and left % BLOCK == 0
            saved = agent.controller.conversation.snapshot_messages()
            kept = sum(len(_pictures(message)) for message in saved)
            assert kept == left + len(requests[-1])
        finally:
            await later.shutdown()

    async def test_a_creature_works_beside_the_user(self, tmp_path, monkeypatch):
        """the desktop is the user's too → a look names their windows → their Krita is
        asked for and shown → a list waits while they work in it and tells how long →
        the panel names the window → a waiting call is stopped and does nothing."""
        monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path / "home"))
        monkeypatch.setattr(run, "SETTLE_STILL_MS", 1.0)
        monkeypatch.setattr(beside, "ASK_EVERY_S", 0.01)
        place = FakePlace("desk.shared", with_user=True)
        monkeypatch.setitem(known._PLACES, place.id, place)
        patch_factories(monkeypatch.setattr, LLMSeam(Painter).build)
        operations.load()
        save_settings({"places": [place.id]})
        folder = tmp_path / "creature"
        folder.mkdir()
        (folder / "config.yaml").write_text(CONFIG)
        (folder / "system.md").write_text("You paint.\n")
        engine = Terrarium(session_dir=str(tmp_path / "sessions"))
        creature = await engine.add_creature(str(folder), pwd=str(tmp_path))
        agent, told = creature.agent, asyncio.Queue()
        notify = agent.output_router.notify_activity

        def watch(kind, detail, metadata=None, **kwargs):
            if kind in ("tool_waiting", "tool_window"):
                told.put_nowait((kind, metadata))
            return notify(kind, detail, metadata=metadata, **kwargs)

        monkeypatch.setattr(agent.output_router, "notify_activity", watch)

        async def turn(name, **values) -> str:
            agent.llm.queue = [[(name, values)]]
            result = await asyncio.wait_for(agent.run("go on"), LIMIT_S)
            assert result.ok, result.error
            return agent.llm.results()[-1][0]

        async def heard() -> tuple[str, dict]:
            return await asyncio.wait_for(told.get(), LIMIT_S)

        await turn("computer_look")
        desktop = place.desktop
        desktop.others = ["Heart - Krita", "Mail"]
        text = await turn("computer_look")
        assert "The user has these open too" in text and "- Mail" in text
        text = await turn("computer_look", window="krita")
        on_screen, _, beside_it = text.partition("The user has these open too")
        assert "- Heart - Krita [0, 0, 400, 300], the user's own" in on_screen
        assert "- Mail" in beside_it and "Krita" not in beside_it

        click = [{"do": "click", "x": 50, "y": 50}]
        desktop.user_in = "Heart - Krita"
        working = asyncio.create_task(turn("computer_do", steps=click))
        kind, waits = await heard()
        assert (kind, waits["waiting_for"]) == ("tool_waiting", "user")
        assert waits["waiting_for_window"] == "Heart - Krita"
        assert desktop.steps == [] and not working.done()
        desktop.user_in = ""
        text = await working
        assert text.startswith("1 step done")
        assert "as the user was working in Heart - Krita" in text
        assert desktop.kinds() == ["click"]
        assert (await heard())[1]["waiting_for"] == ""
        kind, works = await heard()
        assert (kind, works["works_in"]) == ("tool_window", "Heart - Krita")
        assert works["works_in_users"] is True

        stream = await LocalTerrariumService(engine).node_stream(
            "attach.screen",
            {"creature_id": creature.creature_id},
            creature=creature.creature_id,
        )
        async with asyncio.timeout(LIMIT_S):
            async for frame in stream:
                if frame["type"] == "state":
                    assert frame["window"] == {"title": "Heart - Krita", "users": True}
                    break
        await stream.aclose()

        desktop.user_in = "Heart - Krita"
        working = asyncio.create_task(turn("computer_do", steps=click))
        job = (await heard())[1]["job_id"]
        assert agent.stop_awaited_call(job)
        await working
        assert (await heard())[1]["waiting_for"] == ""
        desktop.user_in = ""
        assert desktop.kinds() == ["click"]
        await engine.shutdown()
        assert place.running == set()

    async def test_a_creature_uses_a_phone(self, tmp_path, monkeypatch):
        """a phone is set up and chosen → look → open an app, tap, write → the
        connection drops and the next list works → the user takes over and taps
        while it is away: the tap arrives once → cut off with the finger down: the
        user is told → the engine stops, the phone sleeps → a resumed session wakes
        the same phone."""
        monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path / "home"))
        monkeypatch.setattr(run, "SETTLE_STILL_MS", 1.0)
        fake = use_fake_android(monkeypatch, tmp_path)
        place = fake_android_place(tmp_path)
        monkeypatch.setitem(known._PLACES, place.id, place)
        patch_factories(monkeypatch.setattr, LLMSeam(Painter).build)
        operations.load()
        folder = tmp_path / "creature"
        folder.mkdir()
        (folder / "config.yaml").write_text(CONFIG)
        (folder / "system.md").write_text("You try apps.\n")

        stages = []
        await place.set_up(stages.append)
        assert (await place.state()).status == READY and stages
        save_settings({"places": [place.id]})
        engine = Terrarium(session_dir=str(tmp_path / "sessions"))
        creature = await engine.add_creature(str(folder), pwd=str(tmp_path))

        async def turn(creature, name, **values) -> tuple[str, int]:
            llm = creature.agent.llm
            llm.queue = [[(name, values)]]
            result = await asyncio.wait_for(creature.agent.run("go on"), LIMIT_S)
            assert result.ok, result.error
            return llm.results()[-1]

        def taps() -> list[tuple[int, int, int]]:
            return [said[1:4] for said in phone.told if said[0] == "touch"]

        text, pictures = await turn(creature, "computer_look")
        assert "Screen 72x160." in text and pictures == 1
        phone = fake.phone
        phone.told.clear()
        phone.scripts["am start"] = (0, "Starting")
        text, _ = await turn(
            creature,
            "computer_do",
            steps=[
                {"do": "run", "code": "am start -n notes/.Main"},
                {"do": "click", "x": 30, "y": 40},
                {"do": "type", "text": "hello"},
            ],
        )
        assert text.startswith("3 steps done") and "Starting" in text
        assert taps() == [(0, 30, 40), (1, 30, 40)]
        assert ("text", "hello") in phone.told

        phone.drop(away=2)
        text, _ = await turn(creature, "computer_look")
        assert "Screen 72x160." in text

        stream = await LocalTerrariumService(engine).node_stream(
            "attach.screen",
            {"creature_id": creature.creature_id},
            creature=creature.creature_id,
        )
        frames = []

        async def until(test) -> None:
            async with asyncio.timeout(LIMIT_S):
                while not any(test(frame) for frame in frames):
                    frames.append(await anext(stream))

        async def drop(away: int) -> None:
            phone.drop(away)
            # the end of a connection reaches the other side a moment later
            await asyncio.sleep(0.05)

        await stream.send({"type": "take"})
        await until(lambda frame: frame.get("holder") == "user")
        phone.told.clear()
        await drop(away=3)
        tap = {"do": "click", "x": 11, "y": 12}
        await stream.send({"type": "input", "step": tap})
        async with asyncio.timeout(LIMIT_S):
            while len(taps()) < 2:
                await asyncio.sleep(0.01)
        assert taps() == [(0, 11, 12), (1, 11, 12)]
        assert not any(frame["type"] == "missed" for frame in frames)

        down = {"do": "down", "x": 11, "y": 12}
        await stream.send({"type": "input", "step": down})
        async with asyncio.timeout(LIMIT_S):
            while len(taps()) < 3:
                await asyncio.sleep(0.01)
        await drop(away=0)
        lift = {"do": "up", "x": 50, "y": 90}
        await stream.send({"type": "input", "step": lift})
        await until(lambda frame: frame["type"] == "missed" and frame["sent"])
        await stream.send({"type": "give_back"})
        await stream.aclose()

        phone.files["/sdcard/note.txt"] = b"kept"
        await engine.shutdown()
        assert fake.phones == {}
        assert any(asleep is phone for asleep in fake.asleep.values())
        (saved,) = (tmp_path / "sessions").glob("*.kohakutr")
        later = await Terrarium.resume(str(saved), pwd=str(tmp_path))
        try:
            (creature,) = later.list_creatures()
            text, _ = await turn(
                creature,
                "computer_do",
                steps=[{"do": "wait", "until": {"file": "/sdcard/note.txt"}}],
            )
            assert text.startswith("1 step done") and fake.phone is phone
        finally:
            await later.shutdown()
            fake.end()

    async def test_a_desk_follows_its_creature(self, tmp_path, monkeypatch):
        """two sessions with a creature of the same name each → one is renamed → the
        sessions are merged → split again → the engine stops and one is resumed → it
        is forked: every creature finds its own work again, a fork begins without,
        and deleting a session finds the desks its creatures have now."""
        monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path / "home"))
        place = FakePlace("desk.one")
        monkeypatch.setitem(known._PLACES, place.id, place)
        save_settings({"places": [place.id]})
        # a model from the config, as a session with an injected one is not resumable
        patch_factories(monkeypatch.setattr, LLMSeam(Painter).build)
        folder = tmp_path / "creature"
        folder.mkdir()
        (folder / "config.yaml").write_text(CONFIG)
        (folder / "system.md").write_text("You paint.\n")

        engine = Terrarium(session_dir=str(tmp_path / "sessions"))
        ann, ben = [
            await engine.add_creature(str(folder), pwd=str(tmp_path)) for _ in range(2)
        ]

        async def desk_of(creature):
            """The desktop the creature sees at its next look."""
            creature.agent.llm.queue = [[("computer_look", {})]]
            seen = len(place.screens)
            result = await asyncio.wait_for(creature.agent.run("look"), LIMIT_S)
            assert result.ok, result.error
            text, pictures = creature.agent.llm.results()[-1]
            assert pictures == 1, text
            session = creature.agent.plugins.get_plugin("computer").session()
            # the picture for the conversation is taken over a connection of its own
            left = [screen for screen in place.screens[seen:] if not screen.closed]
            assert len(left) <= 1
            return place.desktops[place.desk_id(session.desk)]

        def session_id(creature) -> str:
            return creature.agent.session_store.meta["session_id"]

        async def owners(*sessions) -> list[str]:
            return sorted(desk.creature for desk in await desks_of(sessions))

        anns, bens = await desk_of(ann), await desk_of(ben)
        assert anns is not bens
        apart = {session_id(ann), session_id(ben)}
        assert len(apart) == 2

        rename_creature(engine, ann, "ann")
        assert await desk_of(ann) is anns
        assert await owners(session_id(ann)) == ["ann"]

        await engine.connect(ann, ben, channel="talk")
        together = session_id(ann)
        assert session_id(ben) == together
        await asyncio.sleep(0)
        # already before anybody uses the computer again
        assert await owners(together) == ["ann", "painter"]
        assert await owners(*(apart - {together})) == []
        assert await desk_of(ann) is anns and await desk_of(ben) is bens

        await engine.disconnect(ann, ben, channel="talk")
        assert session_id(ann) != session_id(ben)
        assert await desk_of(ann) is anns and await desk_of(ben) is bens
        assert await owners(session_id(ann)) == ["ann"]
        assert await owners(session_id(ben)) == ["painter"]
        assert len(place.desktops) == 2

        store = ann.agent.session_store
        saved, sid = str(store.path), session_id(ann)
        child = store.fork(
            str(tmp_path / "sessions" / "child.kohakutr"),
            at_event_id=max(event["event_id"] for _, event in store.get_all_events()),
        )
        forked, forked_id = str(child.path), child.session_id
        child.close(update_status=False)
        await engine.shutdown()

        for path, own in ((saved, True), (forked, False)):
            later = await Terrarium.resume(path, pwd=str(tmp_path))
            try:
                (creature,) = later.list_creatures()
                assert (await desk_of(creature) is anns) is own
            finally:
                await later.shutdown()
        assert len(place.desktops) == 3
        assert await delete_desks_of([sid]) == 0
        assert len(await desks_of([forked_id])) == 1
        left = [id(desktop) for desktop in place.desktops.values()]
        assert id(anns) not in left and id(bens) in left
