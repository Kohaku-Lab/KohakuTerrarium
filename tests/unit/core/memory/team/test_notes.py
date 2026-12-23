"""Unit tests for :mod:`kohakuterrarium.core.memory.team.notes`."""

from types import SimpleNamespace

import pytest

from kohakuterrarium.core.environment import Environment
from kohakuterrarium.core.memory.model import CREATURE, USER, NoteChange
from kohakuterrarium.core.memory.store import NoteConflict, Notes
from kohakuterrarium.core.memory.team.board import TeamHost
from kohakuterrarium.core.memory.team.notes import TeamNotes

KEY = "sk-" + "a1B2" * 12


@pytest.fixture
def team():
    """Two members of one graph, with what was recorded for each."""
    environment, members = Environment(), []

    def add(name):
        agent = SimpleNamespace(
            config=SimpleNamespace(name=name), environment=environment, recorded=[]
        )
        agent.notes = Notes()
        agent.team_notes = TeamNotes(
            agent,
            agent.notes,
            changed=lambda to, change: to.recorded.append(change),
            noticed=lambda *_: None,
            name_of=lambda one: one.config.name.title(),
        )
        members.append(agent)
        return agent

    ada, bob = add("ada"), add("bob")
    environment.team_notes.host = TeamHost(
        agents=lambda: members, linked=lambda: False, changed=lambda: None
    )
    return ada, bob


async def test_the_author_knows_a_note_and_the_others_hear_of_it(team):
    ada, bob = team
    note = await ada.team_notes.write("plan", "one\r\n", CREATURE)
    assert (note.text, note.by, note.where) == ("one", "creature:Ada", "team")
    assert ada.recorded == [note] and bob.recorded == []
    assert ada.team_notes.unseen() == [] and bob.team_notes.unseen() == [note]


async def test_an_unseen_text_is_shown_instead_of_written_over(team):
    ada, bob = team
    await ada.team_notes.write("plan", "one", CREATURE)
    for change in (
        lambda: bob.team_notes.write("plan", "mine", CREATURE),
        lambda: ada.team_notes.write("plan", "mine", USER, base="other"),
        lambda: ada.team_notes.delete("plan", "subagent:explore"),
    ):
        with pytest.raises(NoteConflict) as conflict:
            await change()
        assert conflict.value.current.text == "one"
    await bob.team_notes.edit("plan", "one", "two", CREATURE)
    assert ada.team_notes.get("plan").text == "two"
    with pytest.raises(ValueError, match="no team note 'plans'"):
        await bob.team_notes.edit("plans", "a", "b", CREATURE)


async def test_a_deletion_names_who_did_it_to_those_who_read_the_note(team):
    ada, bob = team
    await ada.team_notes.write("plan", "one", CREATURE)
    bob.team_notes.mark_read(bob.team_notes.get("plan"), CREATURE)
    assert await ada.team_notes.delete("plan", CREATURE)
    assert not await ada.team_notes.delete("plan", CREATURE)
    assert ada.team_notes.unseen() == []
    (gone,) = bob.team_notes.unseen()
    assert (gone.name, gone.text, gone.by) == ("plan", None, "creature:Ada")
    bob.notes.mark_ids(bob.team_notes.ids(gone), None)
    assert bob.team_notes.unseen() == []


async def test_a_renamed_note_tells_its_former_name(team):
    ada, bob = team
    later = await bob.team_notes.write("api", "B", CREATURE)
    other = Environment()
    first = NoteChange(
        name="api", text="A", by=USER, where="team", id="team:1:api", at=later.at - 1
    )
    other.team_notes.put(first)
    bob.environment.team_notes.join(other.team_notes.rows())
    moved = bob.team_notes.get("api-2")
    assert bob.team_notes.former_name(moved) == "api"
    assert ada.team_notes.former_name(moved) == ""
    assert bob.team_notes.former_name(bob.team_notes.get("api")) == ""


async def test_a_key_of_the_user_stays_and_one_of_a_creature_is_masked(team):
    ada, _ = team
    assert KEY not in (await ada.team_notes.write("a", KEY, CREATURE)).text
    assert (await ada.team_notes.write("b", KEY, USER)).text == KEY


async def test_a_note_is_not_lost_when_recording_fails(team):
    ada, bob = team

    def fail(*_):
        raise OSError("full")

    ada.team_notes._changed = fail
    await ada.team_notes.write("plan", "one", CREATURE)
    assert bob.team_notes.get("plan").text == "one"


def test_an_agent_without_an_engine_has_no_board():
    agent = SimpleNamespace(environment=Environment())
    notes = TeamNotes(agent, Notes(), changed=None, noticed=None, name_of=str)
    assert notes.board is None and notes.current() == {} and not notes.shared()
