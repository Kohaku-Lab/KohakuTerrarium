"""``studio/chat/inbox.py``: what was heard becomes one turn, and gets an answer."""

import asyncio

import pytest

from kohakuterrarium.studio.chat import inbox

from tests.helpers.fake_chat import until


@pytest.fixture
async def dm(house, monkeypatch):
    monkeypatch.setattr(inbox, "RETRY_S", (0.05, 0.05))
    monkeypatch.setattr(inbox, "NOT_TAKEN_S", 0.05)
    await house.link()
    return house


async def test_messages_close_together_are_one(dm, chat):
    dm.listener.collect_seconds = 0.3
    dm.write("dm", "ann", "1")
    await asyncio.sleep(0.05)
    dm.write("dm", "ann", "2")
    await until(lambda: dm.listener.heard)
    dm.write("dm", "ann", "3")
    await until(lambda: len(dm.listener.heard) == 2)
    assert dm.listener.heard == [("dm", ["1", "2"], False), ("dm", ["3"], False)]
    assert chat.typed.count("dm") >= 1


async def test_it_is_kept_until_the_answer_is_there(dm):
    dm.write("dm", "ann", "hi")
    await until(lambda: dm.listener.heard)
    dm.door.inbox.ended(failed=False)
    assert dm.door.record.heard, "the end of another turn is not its answer"
    dm.finish()
    assert dm.door.record.heard == []


async def test_a_restart_before_and_after_the_session_had_it(dm):
    dm.write("dm", "ann", "hi")
    await until(lambda: dm.listener.heard)
    await dm.leave()
    await dm.enter()
    await until(lambda: len(dm.listener.heard) == 2)
    dm.door.inbox.began(dm.door.record.heard[0].key)
    await dm.leave()
    await dm.enter()
    await until(lambda: len(dm.listener.heard) == 3)
    assert [begun for _, _, begun in dm.listener.heard] == [False, False, True]


async def test_a_turn_that_fails_is_tried_again_and_said_once(dm, chat):
    dm.write("dm", "ann", "hi")
    for count in (1, 2, 3):
        await until(lambda n=count: len(dm.listener.heard) == n)
        dm.finish(failed=True)
    assert dm.door.record.heard == [], "after the last try it is over"
    sorry = [text for text in chat.texts("dm") if "could not answer" in text]
    assert len(sorry) == 1


async def test_a_later_answer_covers_what_failed(dm, monkeypatch):
    monkeypatch.setattr(inbox, "RETRY_S", (60,))
    dm.write("dm", "ann", "1")
    await until(lambda: dm.listener.heard)
    dm.finish(failed=True)
    dm.write("dm", "ann", "2")
    await until(lambda: len(dm.listener.heard) == 2)
    dm.finish()
    assert dm.door.record.heard == []


async def test_what_the_creature_did_not_take_comes_again(dm):
    dm.listener.trouble = RuntimeError("no session")
    dm.write("dm", "ann", "hi")
    await until(lambda: dm.door.record.heard and dm.door.record.heard[0].again_at)
    dm.listener.trouble = None
    await until(lambda: dm.listener.heard == [("dm", ["hi"], False)])


async def test_a_letter_needs_no_answer(dm):
    dm.listener.opens_turn = False
    dm.write("dm", "ann", "hi")
    await until(lambda: dm.listener.heard and not dm.door.record.heard)
