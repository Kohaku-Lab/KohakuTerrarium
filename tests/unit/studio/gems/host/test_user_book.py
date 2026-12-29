"""The book about the user in the life of two Gems: ``studio/gems/book/hand.py``."""

from kohakuterrarium.modules.plugin.creature import ELSEWHERE
from kohakuterrarium.studio.gems.book.told import HEAD
from tests.helpers.managers.gem_life import DAY, call


async def test_what_one_learns_all_know_and_the_user_has_the_last_word(life, ruby):
    minds, book = life.minds, life.host.book
    jewel = str(life.folder / "jewel")
    jade = await life.host.create({"name": "Jade", "creature": jewel})
    await life.settled()

    async def wakes(who, *does) -> str:
        """What it has read when the wake is over, all of its conversation."""
        minds.gem = [*does, "Noted."]
        who.wake_now()
        await life.settled()
        await life.pass_time(60)
        return minds.given

    # Monday, the 4th of January 2027.
    await wakes(
        ruby,
        call("kt_book", text="Call them Robin"),
        call("kt_book", page="Mum", text="Has a birthday", due="01-07", ahead="2"),
    )
    portrait, mum = book.read()
    line = mum.lines[0]
    assert (line.by["name"], line.source["title"]) == ("Ruby", "Ruby")

    # A plugin that reads its notes learns of its list and of the whole book.
    notes = await ruby.session.creature.agent.memory_notes()
    kept = [(n.name, n.text) for n in notes if n.where == ELSEWHERE]
    assert [name for name, _text in kept] == ["its list", "the book about its user"]
    assert kept[1][1].splitlines()[1] == "- Mum: Has a birthday (due 01-07)"

    read = await wakes(jade, call("kt_book", page="mum"), call("kt_book", page="Dad"))
    assert '- Ruby, Mum: "Has a birthday"' in read
    assert f"{line.id}: Has a birthday (Ruby, 2027-01-04, due 01-07)" in read
    assert "no page 'Dad'" in read
    assert "- Call them Robin" in read and "opens: Mum." in read
    # What it was told once is told.
    assert (await wakes(jade)).count("New in the book") == 1

    # Its user corrects a line: Ruby hears of it, though the line was its own.
    robin = portrait.lines[0]
    book.change(robin.id, text="Call them Rob", now=life.clock.now(), was=robin.text)
    read = await wakes(ruby)
    assert '- your user, who they are: "Call them Rob" instead of' in read
    assert f"- Call them Rob ({robin.id})\n" in read.rpartition(HEAD)[2]

    # The day comes up two days before and on it, once each, with the one that wrote it.
    minds.read.clear()
    await life.pass_time(4 * DAY)
    days = [
        row.partition(": ")[0]
        for text in minds.read
        for row in text.splitlines()
        if row.endswith(f"Mum: Has a birthday ({line.id})")
    ]
    assert days == ["- in 2 days, Thursday 2027-01-07", "- today, Thursday 2027-01-07"]

    # One that goes leaves what it knew.
    await life.host.remove("ruby")
    assert [page.title for page in book.read()] == ["", "Mum"]
