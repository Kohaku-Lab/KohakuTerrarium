"""What a Gem knows of the home it shares: its user's folders, and the others in it."""

from kohakuterrarium.studio.gems.host import desk as desk_module
from tests.helpers.managers.gem_life import call


async def test_it_is_told_where_its_user_keeps_their_things(life, ruby, monkeypatch):
    papers, own = life.folder / "Papers", life.folder / "of the account"
    monkeypatch.setattr(desk_module, "own_folders", lambda: [str(papers)])

    async def told() -> str:
        await life.end()
        await life.begin()
        life.ruby.wake_now()
        await life.settled()
        return life.minds.given

    assert str(papers) in await told()
    # An account that is kept to its folder has its things there.
    life.reach = {"folder": str(own)}
    given = await told()
    assert str(own) in given
    assert str(papers) not in life.ruby.desk.prompt()


async def test_the_second_sees_what_the_first_has_taken_on(life, ruby):
    kind = {"name": "Jade", "creature": str(life.folder / "jewel")}
    jade = await life.host.create(kind)
    await life.settled()
    assert "in hand" not in life.minds.read[-1]

    life.minds.gem = [
        call("kt_work", what="mend the red test of the shop"),
        call("kt_work", what="paint it green", state="idea"),
        call("kt_start", task="sum up", title="Shop"),
        "I mend it.",
    ]
    ruby.wake_now()
    await life.settled()
    jade.wake_now()
    await life.settled()
    (line,) = [x for x in life.minds.read[-1].splitlines() if x.startswith("- Ruby: ")]
    assert "mend the red test of the shop" in line and "session " in line
    assert "green" not in line and "Jade" not in line

    ruby.folder.work.change("g1", now=life.clock.now(), by="user", state="done")
    ruby.wake_now()
    await life.settled()
    assert "- Jade: " not in life.minds.read[-1]
