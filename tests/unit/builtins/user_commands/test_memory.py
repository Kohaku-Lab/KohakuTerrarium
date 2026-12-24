"""``/memory``: the user reads, writes, keeps, shares and deletes the notes of a creature."""

from datetime import date
from types import SimpleNamespace

import pytest

from kohakuterrarium.builtins.user_commands import (
    MemoryCommand,
    get_builtin_user_command,
)
from kohakuterrarium.core.memory.kept.notes import KeptHost, KeptNotes
from kohakuterrarium.core.memory.model import CREATURE, USER
from kohakuterrarium.core.session import Session
from kohakuterrarium.modules.user_command.base import UserCommandContext
from tests.helpers.team import join_team


class _Memory:
    """The memory of a creature and the command on it."""

    def __init__(self, tmp_path):
        session = Session(key="memory")
        self.pad = session.scratchpad
        self.notes = self.pad.notes
        self.agent = SimpleNamespace(
            session=session,
            scratchpad=self.pad,
            config=SimpleNamespace(name="alice", memory={}, agent_path=None),
            executor=SimpleNamespace(_working_dir=tmp_path),
        )

    async def __call__(self, text):
        context = UserCommandContext(agent=self.agent)
        result = await MemoryCommand().execute(text, context)
        return result.error or result.output


@pytest.fixture
def memory(tmp_path):
    return _Memory(tmp_path)


async def test_shows_every_note_whole_and_one_by_name(memory):
    assert await memory("") == "The memory is empty"
    long = "\n".join(f"L{i}" for i in range(200))
    memory.notes.write("plan", long, CREATURE)
    memory.notes.write("budget", "300 EUR", USER)
    memory.pad.set("skills.enabled", "{}")

    assert await memory("") == f"## plan\n{long}\n\n## budget (you)\n300 EUR"
    assert await memory(" plan ") == long
    assert "no note 'x'" in await memory("x")


async def test_the_user_sets_and_deletes_notes(memory):
    await memory('set "my plan" one\n  two')
    note = memory.notes.get("my plan")
    assert (note.text, note.by) == ("one\n  two", USER)
    assert await memory('"my plan"') == "one\n  two"
    for wrong, said in [
        ("set x", "What should 'x' say"),
        ("delete", "Usage: /memory delete"),
        ("delete x", "no note 'x'"),
        ("delete my", "no note 'my'"),
        ("set __x__ y", "kept for the framework"),
    ]:
        assert said in await memory(wrong)
        assert list(memory.notes.current()) == ["my plan"]
    await memory('delete "my plan"')
    assert memory.notes.current() == {}

    memory.pad.set("skills.enabled", "{}")
    for name in ("a", "b"):
        memory.notes.write(name, name, CREATURE)
    assert await memory("clear") == "Deleted 2 notes"
    assert (memory.notes.current(), memory.pad.get("skills.enabled")) == ({}, "{}")


async def test_the_user_keeps_a_note_for_later_sessions(memory):
    quiet = KeptHost(changed=lambda *_: None, noticed=lambda *_: None)
    memory.agent.kept_notes = KeptNotes(memory.agent, memory.notes, quiet)

    assert "no note 'plan'" in await memory("keep plan")
    memory.notes.write("plan", "one", CREATURE)
    assert "later sessions have it too" in await memory("keep plan")
    assert await memory("") == f"## plan (kept, {date.today()}, you)\none"
    assert await memory("set plan two") == "Saved kept note 'plan'"
    assert await memory("plan") == "two"
    memory.notes.write("own", "x", CREATURE)
    assert await memory("clear") == "Deleted 1 note; 1 kept note stays"
    memory.notes.write("plan", "other", CREATURE)
    assert "says something else already:\ntwo" in await memory("keep plan")
    await memory("delete plan")
    assert await memory("delete plan") == "Deleted kept note 'plan'"
    assert await memory("") == "The memory is empty"


async def test_the_user_shares_a_note_with_the_team(memory):
    memory.notes.write("plan", "one", CREATURE)
    assert "memory of this creature is off" in await memory("share plan")
    assert memory.notes.get("plan").text == "one"
    team = join_team(memory.agent, memory.notes)
    assert "every creature of the graph has it" in await memory("share plan")
    assert await memory("") == f"## plan (team, {date.today()}, you)\none"
    assert await memory("clear") == "Deleted 0 notes; 1 team note stays"
    assert await memory("delete plan") == "Deleted team note 'plan'"
    assert team.current() == {}


def test_the_former_names_still_reach_it():
    for name in ("memory", "scratchpad", "pad"):
        assert isinstance(get_builtin_user_command(name), MemoryCommand)
