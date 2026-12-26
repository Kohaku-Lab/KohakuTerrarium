"""``studio/chat/inbox.py``: what was heard becomes one turn, and gets an answer."""

import asyncio
import time
from functools import partial

import pytest

from kohakuterrarium.studio.chat import inbox, texts
from kohakuterrarium.studio.chat.record import GROUP, MINE, ChatRecord, Place
from kohakuterrarium.testing.clock import FakeClock

from tests.helpers.managers.fake_chat import until
from tests.unit.studio.chat.conftest import House, collect


@pytest.fixture
async def dm(house, monkeypatch):
    monkeypatch.setattr(inbox, "RETRY_S", (0.05, 0.05))
    monkeypatch.setattr(inbox, "NOT_TAKEN_S", 0.05)
    await house.link()
    return house


async def test_the_usual_time_and_the_settings_of_a_place(house, chat, monkeypatch):
    monkeypatch.undo()
    mine, group = Place("l", "1", kind=MINE), Place("l", "2", kind=GROUP)
    assert (mine.collects, group.collects) == (2, 10)
    assert Place("l", "3", collect_seconds=0).collects == 0


class Hour:
    """A clock that stands still where it is put."""

    def __init__(self):
        self.at = 1000.0

    def now(self):
        return self.at


async def test_how_long_messages_are_collected(tmp_path):
    record, clock = ChatRecord(tmp_path / "door.json"), Hour()
    box = inbox.Inbox(record, None, clock, None, None)
    mine = Place("l", "1", kind=MINE, collect_seconds=2)
    group = Place("l", "2", kind=GROUP, collect_seconds=10)
    record.places = [mine, group]

    def add(place, number, at):
        clock.at = at
        box.add(place, {"id": str(number)}, str(number))
        return box._collected_at(record.heard[-1])

    assert add(group, 1, 1000) == 1010
    assert add(group, 2, 1008) == 1010, "a group is not waited for"
    box.writing(group, 10)
    assert box._collected_at(record.heard[0]) == 1010
    assert add(mine, 3, 1000) == 1002
    assert add(mine, 4, 1001.5) == 1003.5, "a little after the last one"
    box.writing(mine, 10)
    assert box._collected_at(record.heard[1]) == 1011.5
    assert add(mine, 5, 1005) == 1007, "it is written; the next sign counts again"
    clock.at = 1055
    box.writing(mine, 10)
    assert box._collected_at(record.heard[1]) == 1060, "but not for ever"


async def test_who_writes_on_is_waited_for(dm, chat, monkeypatch):
    dm.write("dm", "ann", "0")
    await until(lambda: dm.listener.heard)
    dm.finish()
    collect(monkeypatch, 0.2)
    dm.write("dm", "ann", "1")
    chat.writes("dm", "ann", 0.6)
    chat.writes("dm", "eve", 30)
    await asyncio.sleep(0.4)
    assert len(dm.listener.heard) == 1
    dm.write("dm", "ann", "2")
    await until(lambda: len(dm.listener.heard) == 2)
    assert dm.listener.heard[1][1] == ["1", "2"]


async def test_the_sign_that_it_writes(dm, chat, monkeypatch):
    monkeypatch.setattr(inbox, "TYPING_EVERY_S", 0.02)
    dm.write("dm", "ann", "1")
    await until(lambda: dm.door.record.heard)
    assert chat.typed == [], "it does not work on it yet"
    await until(lambda: len(chat.typed) > 2)
    dm.finish()
    await asyncio.sleep(0.05)
    count = len(chat.typed)
    (place,) = dm.door.record.places
    dm.door.change_place(place.key, {"shows_typing": False})
    dm.write("dm", "ann", "2")
    await until(lambda: len(dm.listener.heard) == 2)
    await asyncio.sleep(0.05)
    assert len(chat.typed) == count


async def test_messages_close_together_are_one(tmp_path, chat, monkeypatch):
    collect(monkeypatch, 5)
    house = House(tmp_path / "chat", chat)
    house.clock = clock = FakeClock(time.time())

    async def pass_time(seconds):
        await clock.advance(seconds, partial(asyncio.sleep, 0.05))

    await house.enter()
    try:
        await house.link()
        heard, waiting = house.listener.heard, house.door.record
        house.write("dm", "ann", "1")
        await until(lambda: waiting.heard)
        await pass_time(4)
        house.write("dm", "ann", "2")
        await until(lambda: len(waiting.heard[0].messages) == 2)
        await pass_time(4)
        assert heard == []
        await pass_time(1)
        await until(lambda: heard)
        house.write("dm", "ann", "3")
        await until(lambda: len(waiting.heard) == 2)
        await pass_time(5)
        await until(lambda: len(heard) == 2)
        assert heard == [("dm", ["1", "2"], False), ("dm", ["3"], False)]
    finally:
        await house.leave()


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


def _sorry(chat, place="dm"):
    return [text for text in chat.texts(place) if "⚠️" in text]


async def test_an_outage_is_tried_through_and_said_once(dm, chat):
    dm.write("dm", "ann", "hi")
    for count in range(1, 6):
        await until(lambda n=count: len(dm.listener.heard) == n)
        dm.finish(failed=True)
    dm.write("dm", "ann", "still there?")
    await until(lambda: ("dm", ["still there?"], False) in dm.listener.heard)
    dm.finish(failed=True)
    await until(lambda: _sorry(chat))
    await dm.leave()
    await dm.enter()
    assert dm.door.record.outage and len(dm.door.record.heard) == 2
    dm.finish()
    dm.door.inbox.ended(failed=False)
    assert (dm.door.record.heard, dm.door.record.outage) == ([], [])
    assert len(_sorry(chat)) == 1
    dm.write("dm", "ann", "again")
    await until(lambda: dm.door.record.heard and dm.door.record.heard[0].handed)
    dm.finish(failed=True)
    await until(lambda: len(_sorry(chat)) == 2)


async def test_a_money_limit_names_the_way_on_and_is_not_tried_again(dm, chat):
    dm.write("dm", "ann", "hi")
    await until(lambda: dm.listener.heard)
    dm.door.inbox.began(dm.door.record.heard[0].key)
    dm.door.inbox.ended(failed=True, money={"limit": "1.50", "more": "2.00"})
    await until(lambda: len(chat.texts("dm")) == 2)
    said = chat.texts("dm")[-1]
    assert all(part in said for part in ("$1.50", "$2.00", "/more"))
    assert dm.door.record.heard[0].again_at > dm.clock.now() + max(inbox.RETRY_S)


async def test_the_model_is_back_before_the_next_try(dm, monkeypatch):
    monkeypatch.setattr(inbox, "RETRY_S", (3600,))
    dm.write("dm", "ann", "hi")
    await until(lambda: dm.listener.heard)
    dm.finish(failed=True)
    dm.door.inbox.ended(failed=False, with_user=False)
    await until(lambda: len(dm.listener.heard) == 2)


async def test_sorry_in_the_language_of_the_place(dm, chat, monkeypatch):
    monkeypatch.setattr(inbox, "RETRY_S", (3600,))
    dm.write("#work", "ann", "hi", to_bot=True)
    await until(lambda: dm.listener.heard)
    dm.finish()
    (work,) = [p for p in dm.door.record.places if p.kind == "group"]
    work.everybody = True
    dm.write("#work", "bob", "just talking")
    await until(lambda: len(dm.listener.heard) == 2)
    dm.finish(failed=True)
    dm.write("#work", "bob", "你們還在嗎？", to_bot=True)
    await until(lambda: len(dm.listener.heard) == 3)
    dm.finish(failed=True)
    await until(lambda: _sorry(chat, "#work"))
    assert [t.removeprefix("Ruby: ") for t in _sorry(chat, "#work")] == [
        texts.SORRY["zh-TW"]
    ]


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
