"""Integration test for ``kohakuterrarium.computer``: a creature works at a computer.

A real :class:`Terrarium` with a saved session runs a creature from an on-disk
config that says nothing about computers. The user chooses a place in the
settings, the creature works there through the default ``computer`` plugin, and
the user watches and takes over through the node stream behind the panel. The
LLM and the place are the seams; ``tests/helpers/fake_computer.py`` is a
computer made of plain values.
"""

import asyncio
import json


from kohakuterrarium.computer.places import known
from kohakuterrarium.computer.settings import save_settings
from kohakuterrarium.computer.steps import run
from kohakuterrarium.llm.base import NativeToolCall
from kohakuterrarium.studio.node import operations
from kohakuterrarium.terrarium import Terrarium
from kohakuterrarium.terrarium.service.service import LocalTerrariumService
from kohakuterrarium.testing.llm import ScriptedLLM
from tests.helpers.fake_computer import FakePlace

LIMIT_S = 30.0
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


class TestComputerIntegration:
    async def test_a_creature_works_and_the_user_takes_over(
        self, tmp_path, monkeypatch
    ):
        """no place, no tools → the user chooses one → look → a list with a dialog →
        a stop, and the second list of that answer not done → the user takes over,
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

        await stream.send({"type": "take"})
        await until(lambda frame: frame.get("holder") == "user")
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
        assert seen[-1] == {
            **waits,
            "waiting_for": "",
            "waiting_for_tool": "",
            "waiting_for_about": "",
        }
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
        finally:
            await later.shutdown()
