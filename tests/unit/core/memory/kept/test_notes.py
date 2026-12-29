"""Unit tests for :mod:`kohakuterrarium.core.memory.kept.notes`."""

import asyncio
import os
from types import SimpleNamespace

import pytest

from kohakuterrarium.core.memory.kept.notes import KeptHost, KeptNotes, kept_of
from kohakuterrarium.core.memory.model import (
    CREATURE,
    OUTSIDE,
    USER,
    subagent_author,
)
from kohakuterrarium.core.memory.store import NoteConflict, Notes, NotesHost
from kohakuterrarium.utils.config_dir import config_dir


class _Session:
    """One agent with notes of its own and a conversation that can branch."""

    def __init__(self, work, name="ada"):
        self.pair, self.path = (1, 1), {(1, 1)}
        self.recorded, self.noticed = [], []
        self.config = SimpleNamespace(name=name, memory={}, agent_path=None)
        self.executor = SimpleNamespace(_working_dir=work)
        self.notes = Notes()
        self.notes.bind(
            self,
            NotesHost(
                path=lambda a: a.path,
                pair=lambda a: a.pair,
                changed=lambda a, c: None,
                seen=lambda a, ids, pair: None,
            ),
        )
        host = KeptHost(
            changed=lambda a, c: a.recorded.append(c),
            noticed=lambda a, c: a.noticed.append((c.name, c.text)),
        )
        self.kept_notes = KeptNotes(self, self.notes, host)

    def turn(self, *pair):
        self.pair = pair
        self.path = {p for p in self.path if p[0] < pair[0]} | {pair}

    async def news(self):
        await self.kept_notes.refresh()
        found = self.kept_notes.unseen()
        for change in found:
            self.kept_notes.mark_read(change, CREATURE)
        return [(c.name, c.text) for c in found]


@pytest.fixture
async def two(tmp_path):
    sessions = _Session(tmp_path / "work"), _Session(tmp_path / "work", "bob")
    for session in sessions:
        await session.kept_notes.refresh()
    return sessions


async def test_another_session_reads_what_one_keeps(two):
    ada, bob = two
    saved = await ada.kept_notes.write("build", "uv\r\n", CREATURE)
    assert (saved.text, saved.by, ada.recorded) == ("uv", "creature:ada", [saved])
    assert await ada.news() == [], "its own words are no news"
    assert await bob.news() == [("build", "uv")]
    assert bob.noticed == [("build", "uv")] and ada.noticed == []
    assert await bob.news() == [] and len(bob.noticed) == 1
    assert bob.kept_notes.current() == {"build": saved}
    assert kept_of(bob) is bob.kept_notes and kept_of(object()) is None


async def test_nobody_writes_over_a_text_they_have_not_seen(two):
    ada, bob = two
    await ada.kept_notes.write("build", "uv", CREATURE)
    for act in (
        bob.kept_notes.write("build", "pip", CREATURE),
        ada.kept_notes.delete("build", subagent_author("x")),
        ada.kept_notes.write("build", "pip", USER, base=""),
    ):
        with pytest.raises(NoteConflict) as conflict:
            await act
        assert conflict.value.current.text == "uv"
    # The refusal showed the note, so the second attempt is an informed one.
    newer = await bob.kept_notes.write("build", "uv and pip", CREATURE)
    with pytest.raises(NoteConflict):
        await ada.kept_notes.edit("build", "uv", "x", CREATURE)
    await ada.kept_notes.edit("build", " and pip", "", CREATURE)
    with pytest.raises(NoteConflict):
        await bob.kept_notes.delete("build", USER, base=newer.id)
    await ada.kept_notes.delete("build", CREATURE)
    assert await bob.news() == [("build", None)]


async def test_of_two_writes_at_once_one_is_told_of_the_other(two):
    texts = {"ada": "from ada", "bob": "from bob"}
    results = await asyncio.gather(
        *(s.kept_notes.write("plan", texts[s.config.name], CREATURE) for s in two),
        return_exceptions=True,
    )
    (lost,) = [r for r in results if isinstance(r, NoteConflict)]
    (won,) = [r for r in results if not isinstance(r, NoteConflict)]
    assert lost.current.id == won.id


async def test_a_text_that_comes_back_is_news_again(two):
    """Also when all are written within one step of the clock."""
    ada, bob = two
    for text in ("A", "B", "A"):
        await ada.kept_notes.write("plan", text, CREATURE)
        for file in config_dir().rglob("*.md"):
            os.utime(file, (1, 1))
        assert await bob.news() == [("plan", text)]
    await ada.kept_notes.delete("plan", USER)
    assert await bob.news() == [("plan", None)]
    assert await bob.news() == []
    assert bob.noticed[-1] == ("plan", None)
    await ada.kept_notes.write("plan", "A", USER)
    assert await bob.news() == [("plan", "A")]


async def test_a_replaced_answer_leaves_its_note_and_the_next_one_is_told(two):
    ada, _ = two
    ada.turn(2, 1)
    change = await ada.kept_notes.write("plan", "draft", CREATURE)
    ada.turn(2, 2)
    assert ada.notes.was_read(change.id) and not ada.notes.has_seen(change)
    assert not ada.kept_notes.knows("plan")
    assert await ada.news() == [("plan", "draft")]
    assert ada.kept_notes.knows("plan")


async def test_a_sub_agent_replaces_what_it_read_itself(two):
    ada, bob = two
    helper = subagent_author("explore")
    change = await bob.kept_notes.write("plan", "one", CREATURE)
    await ada.kept_notes.refresh()
    ada.kept_notes.mark_read(change, helper)
    assert not ada.notes.has_seen(change)
    await ada.kept_notes.write("plan", "two", helper)
    assert await ada.news() == [("plan", "two")]


async def test_keys_and_text_from_the_web_are_marked(two):
    ada, _ = two
    key = "ghp_" + "a1" * 18
    ada.notes.tool_used("web_fetch")
    mine = await ada.kept_notes.write("key", key, CREATURE)
    theirs = await ada.kept_notes.write("key", key, USER)
    assert (mine.text, mine.after_web) == ("ghp_...[masked]", True)
    assert (theirs.text, theirs.after_web) == (key, False) and theirs.secret


async def test_the_folder_follows_the_creature_and_its_account(two, tmp_path):
    ada, _ = two
    await ada.kept_notes.write("build", "uv", CREATURE)
    ada.executor._working_dir = tmp_path / "elsewhere"
    await ada.kept_notes.refresh()
    assert ada.kept_notes.current() == {}
    ada.executor._working_dir = tmp_path / "work"
    ada.account_dir = str(tmp_path / "account")
    await ada.kept_notes.refresh()
    assert ada.kept_notes.current() == {}
    assert ada.kept_notes.place.path.is_relative_to(tmp_path / "account")


async def test_a_file_edited_by_hand_is_told(two):
    ada, _ = two
    await ada.kept_notes.write("build", "uv", CREATURE)
    file = ada.kept_notes.place.path / "build.md"
    file.write_bytes(b"by hand")
    assert await ada.news() == [("build", "by hand")]
    assert ada.kept_notes.get("build").by == OUTSIDE


async def test_what_cannot_be_done_leaves_the_notes_as_they_are(two, monkeypatch):
    ada, _ = two
    kept = ada.kept_notes
    await kept.write("build", "uv", CREATURE)
    with pytest.raises(ValueError, match="no kept note 'x'"):
        await kept.edit("x", "a", "b", CREATURE)
    with pytest.raises(ValueError, match="is not in"):
        await kept.edit("build", "a", "b", CREATURE)
    with pytest.raises(ValueError):
        await kept.write("__x__", "a", CREATURE)
    assert await kept.delete("x", USER) is False

    def broken(*_):
        raise PermissionError("read-only")

    monkeypatch.setattr(kept._folder, "change", broken)
    with pytest.raises(ValueError, match="not saved: read-only"):
        await kept.write("build", "pip", CREATURE)
    monkeypatch.setattr(kept._folder, "notes", broken)
    await kept.refresh()
    assert kept.get("build").text == "uv"


async def test_a_note_is_saved_also_when_it_cannot_be_recorded(two):
    ada, bob = two

    def broken(agent, change):
        raise RuntimeError("closed")

    ada.kept_notes._host = KeptHost(changed=broken, noticed=broken)
    await ada.kept_notes.write("build", "uv", CREATURE)
    assert await bob.news() == [("build", "uv")]
