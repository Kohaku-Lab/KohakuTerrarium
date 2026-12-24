"""``studio/manage/watch``: what a Gem hears of, and what leaves it asleep."""

import asyncio
import time

import pytest

from tests.helpers.waiting import wait_until


async def _wakes_after(life, start, seconds=60):
    await life.pass_time(seconds)
    return life.wakes(start)


async def test_a_session_nobody_told_it_about_is_silent(life, ruby):
    creature = await life.creature("helper", "Mine")
    start = life.clock.now() + 1
    await creature.agent.run("hello")
    assert await _wakes_after(life, start) == []


async def test_once_is_one_end_and_always_goes_on(life, ruby):
    once = await life.creature("helper", "Once")
    always = await life.creature("helper", "Always")
    for creature, forever in ((once, False), (always, True)):
        path = str(life.engine._session_stores[creature.graph_id].path)
        ruby.watcher.follow(path, always=forever)
    heard = []
    for _ in range(2):
        start = life.clock.now() + 1
        for creature in (once, always):
            await creature.agent.run("hello")
        assert len(await _wakes_after(life, start)) == 1
        heard.append([name for name in ("Once", "Always") if name in _news(life)])
    assert heard == [["Once", "Always"], ["Always"]]


def _news(life):
    text = life.minds.read[-1]
    return text[text.index("What happened") : text.index("Your list")]


async def test_without_a_pause_no_end_is_missed(life, ruby):
    creature = await life.creature("helper", "Mine")
    path = str(life.engine._session_stores[creature.graph_id].path)
    ruby.watcher.follow(path, always=True)
    life.host.change("ruby", {"settings": {"collect_seconds": 0}})
    await life.settled()
    start = life.clock.now() + 1
    await creature.agent.run("hello")
    (wake,) = await _wakes_after(life, start)
    assert wake["reasons"] == ["a session has finished: Mine"]


async def test_a_session_that_makes_much_news_is_told_together(life, ruby):
    creature = await life.creature("helper", "Busy")
    path = str(life.engine._session_stores[creature.graph_id].path)
    ruby.watcher.follow(path, always=True)
    start = life.clock.now() + 1
    for _ in range(60):
        await creature.agent.run("hello")
        await life.pass_time(55)
    calm = ruby.gem.settings.calm_wakes_per_hour
    longest = ruby.gem.settings.longest_collect_seconds
    assert calm <= len(life.wakes(start)) <= calm + 5 + 3600 / longest


@pytest.mark.parametrize("slow", ["", "file", "wake"])
async def test_what_the_user_interrupts_is_no_reason(life, ruby, monkeypatch, slow):
    creature = await life.creature("helper", "Mine")
    await life.service.toggle_plugin(creature.creature_id, "permgate", False)
    store = life.engine._session_stores[creature.graph_id]
    ruby.watcher.follow(str(store.path), always=True)
    if slow == "file":
        write = store.append_event
        monkeypatch.setattr(store, "append_event", _slowly(write))
    task = asyncio.create_task(creature.agent.run("[direct from me] ask first"))
    await wait_until(
        lambda: (creature.turn_status() or {}).get("state") == "waiting",
        what="the question",
    )
    if slow == "wake":
        ready = ruby.session.ready

        async def late():
            await asyncio.sleep(0.2)
            return await ready()

        monkeypatch.setattr(ruby.session, "ready", late)
    await life.settled()
    start = life.clock.now() + 1
    await life.pass_time(60)
    assert len(life.wakes(start)) == 1, "the question woke it"
    start = life.clock.now() + 1
    await life.service.interrupt(creature.creature_id)
    await task
    assert await _wakes_after(life, start) == []


def _slowly(write):
    def slow(*args, **kwargs):
        time.sleep(0.05)
        return write(*args, **kwargs)

    return slow


async def test_a_creature_that_moves_to_another_graph_is_followed(life, ruby):
    one = await life.creature("helper", "One")
    two = await life.creature("helper", "Two")
    for creature in (one, two):
        path = str(life.engine._session_stores[creature.graph_id].path)
        ruby.watcher.follow(path, always=True)
    start = life.clock.now() + 1
    await life.engine.connect(one.creature_id, two.creature_id, channel="talk")
    assert one.graph_id == two.graph_id
    assert await _wakes_after(life, start) == [], "a merge itself is no news"
    path = str(life.engine._session_stores[one.graph_id].path)
    assert path in ruby.gem.state.follows
    await two.agent.run("hello")
    assert len(await _wakes_after(life, start)) == 1


async def test_what_a_new_branch_repeats_is_no_news(life, ruby):
    creature = await life.creature("helper", "Followed")
    store = life.engine._session_stores[creature.graph_id]
    ruby.watcher.follow(str(store.path), always=True)
    touched = []
    ruby.watcher._touch = touched.append
    for carried in ({"carried": True}, {}):
        store.append_event("helper", "processing_end", dict(carried))
        await asyncio.sleep(0)
        assert len(touched) == (0 if carried else 1)


async def test_what_was_followed_in_an_older_format_is_still_heard(life, ruby):
    creature = await life.creature("helper", "Mine")
    path = str(life.engine._session_stores[creature.graph_id].path)
    ruby.gem.state.follows = {f"{path}.v3": "always"}
    ruby.watcher.stop()
    ruby.watcher.start()
    assert ruby.gem.state.follows == {path: "always"}
    start = life.clock.now() + 1
    await creature.agent.run("hello")
    assert len(await _wakes_after(life, start)) == 1
    ruby.watcher.unfollow(f"{path}-v4")
    assert ruby.gem.state.follows == {}
