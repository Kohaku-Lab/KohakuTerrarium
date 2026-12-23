"""``studio/gems/host/gem.py``, ``session.py`` and ``turn.py``: odd moments of a life."""

import asyncio

from tests.helpers.gem_life import HOUR, call
from tests.helpers.waiting import wait_until


async def _hang(life, ruby):
    """Wake it into a turn that does not end by itself."""
    life.minds.hold = asyncio.Event()
    ruby.wake_now()
    await wait_until(lambda: ruby.session.creature.agent._processing_lock.locked())


async def test_a_turn_without_end_is_stopped_and_tried_again(life, ruby):
    start = life.clock.now()
    await _hang(life, ruby)
    limit = ruby.gem.settings.longest_turn_hours * HOUR
    life.clock._now += limit
    ruby._changed.set()
    await wait_until(lambda: ruby.gem.state.last_end >= start + limit)
    life.minds.release()
    await life.pass_time(6 * 60)
    stopped, again = life.wakes(start)
    assert (stopped["outcome"], again["outcome"]) == ("failed", "done")
    assert "took too long" in stopped["error"]


async def test_rest_interrupts_and_only_the_user_wakes_it(life, ruby):
    await _hang(life, ruby)
    resting = asyncio.create_task(ruby.rest())
    await wait_until(lambda: ruby.gem.state.open_wake is None)
    life.minds.release()
    await resting
    await life.settled()
    assert ruby.state() == "resting"
    start = life.clock.now() + 1
    ruby.hear({"kind": "message", "wake": True, "title": "", "text": "x"} | WHO)
    await life.pass_time(HOUR)
    assert life.wakes(start) == []
    ruby.wake_now()
    await life.settled()
    assert life.wakes(start)[0]["reasons"][0] == "the user woke you"
    assert ruby.state() == "waiting"
    await ruby.rest()
    await ruby.rest(end=True)
    assert ruby.state() == "waiting"


WHO = {"session": "s", "creature": "Friend", "path": ""}


async def test_news_of_a_failed_wake_is_told_again_but_does_not_hurry(life, ruby):
    life.minds.down = True
    start = life.clock.now()
    ruby.hear({"kind": "message", "wake": True, "title": "", "text": "help"} | WHO)
    await life.settled()
    await life.pass_time(60)
    assert len(life.wakes(start)) == 1
    life.minds.down = False
    await life.pass_time(5 * 60)
    assert len(life.wakes(start)) == 2
    assert 'Friend writes to you > "help"' in life.minds.read[-1]
    await life.pass_time(HOUR)
    assert len(life.wakes(start)) == 2


async def test_talking_to_the_user_is_no_wake_and_none_begins_meanwhile(life, ruby):
    life.minds.hold = asyncio.Event()
    creature = ruby.session.creature
    chat = asyncio.create_task(creature.agent.run("hello Ruby"))
    await wait_until(lambda: creature.agent._processing_lock.locked())
    start = life.clock.now()
    ruby.wake_now()
    await asyncio.sleep(0.1)
    assert ruby.state() == "working" and ruby.gem.state.open_wake is None
    life.minds.release()
    await chat
    await life.pass_time(60)
    assert len(life.wakes(start)) == 1


async def test_an_unknown_creature_is_said_and_can_be_corrected(life):
    gem = await life.host.create({"name": "Opal", "creature": "nobody"})
    await life.settled()
    assert "no creature or team 'nobody'" in gem.gem.state.error
    life.host.change("opal", {"creature": str(life.folder / "jewel")})
    gem.wake_now()
    await life.settled()
    assert gem.gem.state.error == "" and gem.session.id


async def test_its_own_question_is_closed_too(life, ruby):
    life.minds.gem = [call("ask_user", question="May I?"), "I decided myself."]
    ruby.wake_now()
    await life.pass_time(31 * 60)
    assert life.wakes()[-1]["outcome"] == "done"
