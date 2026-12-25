"""Unit tests for the ``memory`` tool and its former name ``scratchpad``."""

from pathlib import Path
from types import SimpleNamespace

import pytest

from kohakuterrarium.builtins.tools.memory import MemoryTool
from kohakuterrarium.builtins.tools.scratchpad_tool import ScratchpadTool
from kohakuterrarium.core.memory.kept.notes import KeptHost, KeptNotes
from kohakuterrarium.core.memory.model import CREATURE, KEPT, TEAM, USER
from kohakuterrarium.core.session import Session
from kohakuterrarium.core.registry import Registry
from kohakuterrarium.core.tools.schemas import tool_parameters
from kohakuterrarium.modules.tool.base import ToolContext
from tests.helpers.creatures.team import join_team


@pytest.fixture
def context():
    return ToolContext(agent_name="a", session=Session(key="k"), working_dir=Path("."))


@pytest.fixture
def notes(context):
    return context.session.scratchpad.notes


async def _call(tool, context, **args):
    result = await tool.execute(args, context=context)
    return result.error or result.output


async def test_write_edit_read_and_delete(context, notes):
    tool = MemoryTool()
    assert await _call(tool, context, action="read") == "(no notes)"
    said = await _call(tool, context, action="write", name="plan", content="a\nb")
    assert said == "Saved note 'plan'"
    await _call(tool, context, action="edit", name="plan", old="a", content="c")
    assert await _call(tool, context, action="read", name="plan") == "c\nb"
    assert "- plan (3 characters, " in await _call(tool, context, action="read")
    assert await _call(tool, context, action="delete", name="plan") == (
        "Deleted note 'plan'"
    )
    assert "no note 'plan'" in await _call(tool, context, action="delete", name="plan")
    assert len(notes) == 0


async def test_reading_a_wrong_name_shows_the_right_ones(context, notes):
    notes.write("plan", "x", CREATURE)
    said = await _call(MemoryTool(), context, action="read", name="plans")
    assert said.startswith("There is no note 'plans'. Notes:\n- plan (")


async def test_a_call_that_cannot_work_says_what_to_do(context):
    tool = MemoryTool()
    assert "Unknown action 'set'" in await _call(tool, context, action="set")
    assert "needs a name" in await _call(tool, context, action="write", content="x")
    assert "Use delete" in await _call(tool, context, action="write", name="a")


async def test_a_masked_key_is_mentioned(context, notes):
    key = "ghp_" + "a1" * 18
    said = await _call(MemoryTool(), context, action="write", name="k", content=key)
    assert "was masked" in said and notes.get("k").text == "ghp_...[masked]"


@pytest.mark.parametrize("tool", [MemoryTool(), ScratchpadTool()])
async def test_a_change_of_the_user_is_shown_before_it_is_written_over(
    context, notes, tool
):
    notes.write("plan", "the first text", CREATURE)
    notes.write("plan", "the user's text", USER)
    args = (
        {"action": "write", "name": "plan", "content": "mine"}
        if isinstance(tool, MemoryTool)
        else {"action": "set", "key": "plan", "value": "mine"}
    )
    said = await _call(tool, context, **args)
    assert said == (
        "Not done: the user changed note 'plan' after you last saw it. "
        "It says now:\nthe user's text\n[Call again if you still mean it.]"
    )
    await _call(tool, context, **args)
    assert notes.get("plan").text == "mine"


async def test_reading_a_change_is_seeing_it(context, notes):
    notes.write("plan", "typed", USER)
    await _call(MemoryTool(), context, action="read", name="plan")
    said = await _call(MemoryTool(), context, action="write", name="plan", content="m")
    assert said == "Saved note 'plan'"


async def test_a_sub_agent_is_named_and_does_not_see_for_the_creature(context, notes):
    notes.write("plan", "typed", USER)
    context.subagent = "explore"
    await _call(MemoryTool(), context, action="read", name="plan")
    await _call(MemoryTool(), context, action="write", name="found", content="x")
    assert notes.get("found").by == "subagent:explore"
    assert {c.name for c in notes.unseen()} == {"plan", "found"}


async def test_what_code_keeps_is_read_by_name_and_not_listed(context):
    context.session.scratchpad.set("goal_state", "open")
    tool = MemoryTool()
    assert await _call(tool, context, action="read", name="goal_state") == "open"
    assert await _call(tool, context, action="read") == "(no notes)"


async def test_the_former_tool_works_on_the_same_notes(context, notes):
    tool = ScratchpadTool()
    context.session.scratchpad.set("skills.enabled", "{}")
    assert await _call(tool, context, action="set", key="plan", value="x") == (
        "Set 'plan'"
    )
    assert notes.get("plan").by == CREATURE
    assert await _call(tool, context, action="get", key="plan") == "x"
    assert await _call(tool, context, action="get", key="no") == "Key 'no' not found"
    assert await _call(tool, context, action="list") == "- plan"
    assert "kept for the framework" in await _call(
        tool, context, action="get", key="__a__"
    )
    assert "Key is required" in await _call(tool, context, action="set")
    assert "Unknown action" in await _call(tool, context, action="write")
    assert await _call(tool, context, action="delete", key="plan") == "Deleted 'plan'"
    await _call(tool, context, action="set", key="plan", value="x")
    await _call(tool, context, action="clear")
    assert len(notes) == 0
    assert context.session.scratchpad.get("skills.enabled") == "{}"


@pytest.fixture
def kept(context, notes, tmp_path):
    agent = SimpleNamespace(
        config=SimpleNamespace(name="a", memory={}, agent_path=None),
        executor=SimpleNamespace(_working_dir=tmp_path),
    )
    quiet = KeptHost(changed=lambda *_: None, noticed=lambda *_: None)
    agent.kept_notes = KeptNotes(agent, notes, quiet)
    context.agent = agent
    return agent.kept_notes


async def test_a_note_is_kept_and_found_without_naming_the_place(context, notes, kept):
    tool = MemoryTool()
    keep = {"name": "build", "content": "uv", "where": "kept"}
    said = await _call(tool, context, action="write", **keep)
    assert said == "Saved kept note 'build'" and len(notes) == 0
    said = await _call(tool, context, action="write", name="build", content="uv run")
    assert said == "Saved kept note 'build'"
    await _call(tool, context, action="edit", name="build", old="run", content="x")
    assert await _call(tool, context, action="read", name="build") == "uv x"
    await _call(tool, context, action="write", name="plan", content="one")
    listed = await _call(tool, context, action="read")
    assert "- build (kept, 4 characters" in listed and "- plan (3 char" in listed
    assert "build" not in await _call(tool, context, action="read", where="session")
    assert "plan" not in await _call(tool, context, action="read", where="kept")
    said = await _call(tool, context, action="delete", name="build")
    assert said == "Deleted kept note 'build'" and kept.current() == {}


async def test_a_note_of_the_session_is_moved(context, notes, kept):
    tool = MemoryTool()
    await _call(tool, context, action="write", name="plan", content="one")
    keep = {"name": "plan", "content": "two", "where": "kept"}
    await _call(tool, context, action="write", **keep)
    assert (notes.get("plan"), kept.get("plan").text) == (None, "two")
    here = {"name": "plan", "content": "three", "where": "session"}
    said = await _call(tool, context, action="write", **here)
    assert "The kept note 'plan' stays too" in said
    assert (notes.get("plan").text, kept.get("plan").text) == ("three", "two")


async def test_a_kept_note_changed_by_someone_else_is_shown_first(context, kept):
    tool = MemoryTool()
    await kept.write("plan", "theirs", USER)
    call = {"action": "write", "name": "plan", "content": "mine"}
    said = await _call(tool, context, **call)
    assert "you had not read kept note 'plan'" in said
    assert "last changed by the user" in said
    assert "theirs" in said
    assert await _call(tool, context, **call) == "Saved kept note 'plan'"


async def test_a_place_that_is_not_there(context, notes):
    tool = MemoryTool()
    assert "Unknown place" in await _call(tool, context, action="read", where="x")
    said = await _call(tool, context, action="read", where=KEPT)
    assert "no kept notes here" in said
    said = await _call(tool, context, action="write", name="a", content="x", where=TEAM)
    assert said == "There is no team here. Use session"
    context.agent = SimpleNamespace(config=SimpleNamespace(name="a"))
    team = join_team(context.agent, notes)
    said = await _call(tool, context, action="read", where="x")
    assert not team.shared() and said == "Unknown place 'x'. Use session"


async def test_a_team_note_is_found_before_a_kept_one(context, notes, kept):
    team, tool = join_team(context.agent, notes, object()), MemoryTool()
    await kept.write("plan", "kept", CREATURE)
    notes.write("plan", "own", CREATURE)
    share = {"name": "plan", "content": "shared", "where": TEAM}
    assert await _call(tool, context, action="write", **share) == (
        "Saved team note 'plan'"
    )
    assert (notes.get("plan"), kept.get("plan").text) == (None, "kept")
    await _call(tool, context, action="edit", name="plan", old="shared", content="s")
    assert await _call(tool, context, action="read", name="plan") == "s"
    listed = await _call(tool, context, action="read")
    assert "- plan (team, 1 char" in listed and "- plan (kept, 4 char" in listed
    said = await _call(tool, context, action="delete", name="plan")
    assert said == "Deleted team note 'plan'" and team.current() == {}


def test_the_model_is_offered_a_team_only_while_it_has_one():
    tool, registry = MemoryTool(), Registry()
    registry.register_tool(tool)

    def where():
        return tool_parameters(registry, "memory")["properties"]["where"]

    alone = where()
    assert alone["enum"] == ["session", "kept"] and "team" not in str(alone)
    tool.has_team = lambda: True
    assert where()["enum"] == ["session", "team", "kept"]
    assert "your team has the note too" in where()["description"]
    tool.has_team = lambda: False
    assert where() == alone
