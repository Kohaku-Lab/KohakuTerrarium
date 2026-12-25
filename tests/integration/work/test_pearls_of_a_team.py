"""A pearl of one creature is changed by others of its team, as far as they may."""

import json

import pytest
from PIL import Image

from kohakuterrarium.llm.base import NativeToolCall
from kohakuterrarium.session.pearls.texts import text_digest
from kohakuterrarium.terrarium import LocalTerrariumService, Terrarium
from kohakuterrarium.testing.llm import ScriptedLLM
from tests.helpers.creatures.pearl_agents import PageOutput

pytestmark = pytest.mark.timeout(60)

CREATURE = """\
name: {name}
system_prompt: "You write."
controller:
  tool_format: native
input:
  type: none
output:
  type: stdout
tools:
  - name: canvas
    type: builtin
"""


class Hand(ScriptedLLM):
    """Calls ``canvas`` once in a turn with what it is given."""

    def __init__(self) -> None:
        super().__init__()
        self.args: dict | None = None
        self.last_tool_calls: list[NativeToolCall] = []

    async def chat(self, messages, **kwargs):
        self.call_log.append(self._normalize_messages(messages))
        self.call_count += 1
        self.last_tool_calls, args = [], self.args
        self.args = None
        if args is not None:
            name = f"call_{self.call_count}"
            call = NativeToolCall(name, "canvas", json.dumps(args))
            self.last_tool_calls = [call]
        yield "" if args else "Done."


class Team:
    """boss (privileged) spawned alice and dave, and alice spawned carol."""

    def __init__(self, engine: Terrarium, folder) -> None:
        self.engine, self.folder = engine, folder
        self.service = LocalTerrariumService(engine)
        self.hands: dict[str, Hand] = {}
        self.ids: dict[str, str] = {}

    async def join(self, name: str, parent: str = "", works_in: str = ".") -> None:
        config = self.folder / name
        config.mkdir()
        (config / "config.yaml").write_text(CREATURE.format(name=name), "utf-8")
        self.hands[name] = Hand()
        boss = self.ids.get("boss")
        made = await self.engine.add_creature(
            str(config),
            llm=self.hands[name],
            pwd=str(self.folder / works_in),
            graph=self.engine.get_creature(boss).graph_id if boss else None,
            parent_creature_id=self.ids.get(parent),
        )
        self.ids[name] = made.creature_id
        if boss:
            await self.engine.connect(boss, made.creature_id, channel="team")

    async def canvas(self, name: str, **args) -> str:
        """What the canvas tool answers ``name``."""
        hand = self.hands[name]
        hand.args = args
        await self.engine.get_creature(self.ids[name]).agent.run("go on")
        return str(hand.call_log[-1][-1]["content"])

    async def make(self, name: str, kind: str, title: str, **what) -> str:
        said = await self.canvas(name, action="make", kind=kind, title=title, **what)
        assert "version 1" in said, said
        return said.split(f"{kind} ", 1)[1].split()[0]

    async def versions(self, name: str, pearl: str) -> list[tuple]:
        """Who made each version of a pearl, as the page lists it under ``name``."""
        found = await self.service.list_pearls(self.ids[name])
        (one,) = [one for one in found["pearls"] if one["pearl_id"] == pearl]
        return [(v["made_by"], v.get("by")) for v in one["versions"]]


async def test_a_privileged_creature_changes_the_pearls_of_the_others(tmp_path):
    async with Terrarium(session_dir=str(tmp_path / "sessions")) as engine:
        team = Team(engine, tmp_path)
        atelier = tmp_path / "atelier"
        atelier.mkdir()
        await team.join("boss")
        await team.join("alice", "boss", works_in="atelier")
        await team.join("dave", "boss")
        await team.join("carol", "alice")
        viewer = PageOutput()
        alice = engine.get_creature(team.ids["alice"]).agent
        alice.output_router.add_secondary(viewer)
        plan = await team.make("alice", "doc", "Plan", content="# Plan\n\nOne\n")
        page = await team.make("alice", "page", "Clock", content="<p>noon</p>")
        Image.new("RGB", (2, 2), "red").save(atelier / "a.png")
        Image.new("RGB", (2, 2), "blue").save(tmp_path / "b.png")
        cat = await team.make("alice", "image", "Cat", path="a.png")
        edit = {"action": "edit", "pearl": plan}

        # One that alice did not spawn and that is not privileged only reads it.
        refused = await team.canvas("dave", **edit, content="mine")
        assert "alice made this pearl and is not in your team" in refused
        assert "One" in await team.canvas("dave", action="read", pearl=plan)

        # What the privileged one has not seen, it is shown first.
        two = [{"find": "One", "replace": "Two"}]
        said = await team.canvas("boss", **edit, edits=two)
        assert "Nothing was changed" in said and "made by alice" in said
        said = await team.canvas("boss", **edit, edits=two)
        assert f"doc {plan} is now version 2" in said
        # The pearl stays alice's, who reads of it and goes on from there.
        assert await team.versions("alice", plan) == [
            ("creature", None),
            ("creature", "boss"),
        ]
        three = [{"find": "# Plan", "replace": "# The plan"}]
        said = await team.canvas("alice", **edit, edits=three)
        assert "boss had made version 2 meanwhile" in said
        assert "is now version 3" in said
        read = str(team.hands["alice"].call_log[-1])
        assert read.count(f"[canvas] boss changed doc {plan}") == 1
        text = await team.canvas("carol", action="read", pearl=plan)
        assert "# The plan" in text and "Two" in text

        # Another title alone is told too, by whoever gave it.
        await team.canvas("boss", action="read", pearl=plan)
        assert 'now called "Aim"' in await team.canvas("boss", **edit, title="Aim")
        (newest,) = [
            one["versions"][-1]["version_id"]
            for one in (await team.service.list_pearls(team.ids["alice"]))["pearls"]
            if one["pearl_id"] == plan
        ]
        await team.canvas("alice", action="read", pearl=plan)
        read = str(team.hands["alice"].call_log[-1])
        assert f'[canvas] boss changed doc {plan} "Aim"' in read
        await team.service.save_pearl(
            team.ids["alice"], pearl_id=plan, based_on=newest, title="Goal"
        )
        await team.canvas("alice", action="read", pearl=plan)
        read = str(team.hands["alice"].call_log[-1])
        assert f'[canvas] The user changed doc {plan} "Goal"' in read

        # The open page and the picture change with alice as well.
        await team.canvas("boss", action="read", pearl=page)
        pictures = '<img src="a.png"><img src="b.png">'
        html = {"action": "edit", "pearl": page, "content": f"<p>dusk</p>{pictures}"}
        said = await team.canvas("boss", **html)
        assert "is now version 2" in said
        # The page looks for its pictures where alice works.
        assert f"{atelier.resolve()}, the working folder of alice: b.png" in said
        redrawn = [one for one in viewer.widget_events if one.update_target == page]
        assert redrawn[-1].payload["spec"]["sha256"] == text_digest(html["content"])
        await team.canvas("boss", action="read", pearl=cat)
        said = await team.canvas("boss", action="edit", pearl=cat, path="b.png")
        assert f"image {cat} version 2" in said
        assert await team.versions("alice", cat) == [
            ("creature", None),
            ("creature", "boss"),
        ]
        mine = await team.service.list_pearls(team.ids["boss"])
        assert mine["pearls"] == []

        # A creature changes the pearls of those it spawned.
        note = await team.make("carol", "doc", "Note", content="draft")
        await team.canvas("alice", action="read", pearl=note)
        fix = {"action": "edit", "pearl": note, "content": "final"}
        assert "is now version 2" in await team.canvas("alice", **fix)
        assert (await team.versions("carol", note))[-1] == ("creature", "alice")

        # Once alice has left, what it made is still the privileged one's to change.
        await engine.remove_creature(team.ids["alice"])
        await team.canvas("boss", action="read", pearl=plan)
        said = await team.canvas("boss", **edit, content="# Done\n")
        assert "is now version 4" in said, said
        html["content"] = f"<p>night</p>{pictures}"
        said = await team.canvas("boss", **html)
        assert "is now version 3" in said
        assert "alice has left" in said and "a.png, b.png" in said
        assert "night" in await team.canvas("dave", action="read", pearl=page)
        refused = await team.canvas("dave", **edit, content="mine")
        assert "alice made this pearl and has left" in refused
        assert "# Done" in await team.canvas("carol", action="read", pearl=plan)
