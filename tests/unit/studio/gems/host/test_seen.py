"""``studio/gems/host``: an answer it has read itself does not wake it once more."""

import asyncio
from functools import partial

import pytest

from kohakuterrarium.studio.manage.targets import session_path

from tests.helpers.managers.gem_life import call
from tests.helpers.waiting import wait_until


async def _follow_one(life, ruby, answer="hello"):
    """A session it hears from, whose creature has just ended a turn."""
    creature = await life.creature("helper", "Mine")
    path = session_path(life.service, creature.graph_id)
    ruby.watcher.follow(path, always=True)
    await creature.agent.run(answer)
    return creature


async def _it_waits(life):
    """For a time, also while its turn goes on."""
    await asyncio.sleep(0)
    await wait_until(lambda: life.clock.waiters)


@pytest.mark.parametrize("heard", ["before it looks", "after it looked"])
@pytest.mark.parametrize("inside", ["a talk", "a wake"])
async def test_what_it_looked_at_is_no_news(life, ruby, heard, inside):
    agent = ruby.session.creature.agent
    start, known = life.clock.now() + 1, ruby.folder.news.last_seq
    life.minds.hold = asyncio.Event()
    if inside == "a talk":
        turn = asyncio.create_task(agent.run("what does Mine do?"))
    else:
        turn = asyncio.create_task(asyncio.sleep(0))
        ruby.wake_now()
    await wait_until(lambda: life.minds.held)
    creature = await _follow_one(life, ruby)
    if heard == "before it looks":
        await life.clock.advance(10, partial(_it_waits, life))
        await wait_until(lambda: ruby.folder.news.last_seq > known)
    life.minds.gem = [call("kt_look", at=life.file_of(creature)), "It is done."]
    life.minds.release()
    await turn
    await life.settled()
    assert "All done." in life.minds.read[-1]
    await life.pass_time(120)
    assert life.wakes(start) == []

    # What the session does after that is news again.
    await creature.agent.run("go on")
    life.minds.gem = ["The text is written."]
    await life.pass_time(120)
    (wake,) = life.wakes(start)
    assert wake["reasons"] == ["a session has finished: Mine"]
    # What it says of it alone is no quiet wake: the user would miss the result.
    assert wake["said"] == "The text is written." and not wake["nothing"]


@pytest.mark.parametrize("case", ["its turn fails", "it saw only the list"])
async def test_what_it_did_not_read_wakes_it(life, ruby, case):
    creature = await _follow_one(life, ruby)
    before, fails = len(life.wakes()), case == "its turn fails"
    look = call("kt_look", at=life.file_of(creature)) if fails else call("kt_look")

    def answer(_last):
        life.minds.fails = int(fails)
        return look

    life.minds.gem = [answer]
    agent = ruby.session.creature.agent
    await asyncio.gather(agent.run("what is new?"), return_exceptions=True)
    await life.settled()
    await life.pass_time(120)
    (wake,) = life.wakes()[before:]
    assert wake["reasons"] == ["a session has finished: Mine"]
    assert "All done." in life.minds.read[-1]


async def test_a_cost_that_cannot_be_read_does_not_keep_it_asleep(
    life, ruby, monkeypatch
):
    def broken(*_args):
        raise OSError("the file is away")

    agent, before = ruby.session.creature.agent, len(life.wakes())
    monkeypatch.setattr(agent.session_store, "get_turn_rollup", broken)
    life.minds.gem = [call("kt_work", what="tidy up"), "Noted."]
    await agent.run("please tidy up")
    ruby.wake_now()
    await life.settled()
    assert len(life.wakes()) == before + 1
    (talk,) = life.talks()
    assert [did["do"] for did in talk["did"]] == ["noted"]
