"""``studio/chat/delivery.py``: every message arrives once and in order."""

import pytest

from kohakuterrarium.modules.chat_app.base import (
    ChatApp,
    ChatRefused,
    MessageRefused,
    NotNow,
)
from kohakuterrarium.testing.chat_app import FakeChatApp

from tests.helpers.fake_chat import until


@pytest.fixture
async def dm(house):
    await house.link()
    house.write("dm", "ann", "hi")
    await until(lambda: house.listener.heard)
    house.finish()
    return house


def _bot(chat, place="dm"):
    return [text for text in chat.texts(place) if text.startswith("Ruby: ")]


async def _all_sent(house):
    door = house.door
    await until(
        lambda: all(p.sent == door._outbox.last_seq for p in door.record.places)
    )


async def test_in_order_and_each_source_once(dm, chat):
    for number in (1, 2, 2, 3):
        assert dm.door.say(f"m{number}", source=str(number))
    await _all_sent(dm)
    assert _bot(chat) == ["Ruby: m1", "Ruby: m2", "Ruby: m3"]
    await dm.leave()
    await dm.enter()
    dm.door.say("m3", source="3")
    dm.door.say("m4", source="4")
    await until(lambda: "Ruby: m4" in _bot(chat))
    assert _bot(chat).count("Ruby: m3") == 1


async def test_a_new_place_does_not_get_the_past(dm, chat):
    dm.door.say("old", source="1")
    chat.place("second", alone=True)
    dm.write("second", "ann", "hi")
    await until(lambda: len(dm.door.record.places) == 2)
    dm.door.say("new", source="2")
    await until(lambda: _bot(chat, "second"))
    assert _bot(chat, "second") == ["Ruby: new"]


async def test_the_words_of_the_user(dm, chat, monkeypatch):
    first = dm.door.record.places[0].key
    assert not dm.door.say("typed there", source="1", user=True, not_to=first)
    dm.door.say("typed in KT", source="2", user=True)
    await until(lambda: "ann: typed in KT" in chat.texts("dm"))
    monkeypatch.setattr(FakeChatApp, "shows_user", False)
    dm.door.say("not for this app", source="3", user=True)
    dm.door.say("answer", source="4")
    await until(lambda: "Ruby: answer" in _bot(chat))
    assert "ann: not for this app" not in chat.texts("dm")


async def test_an_answer_that_got_lost_is_not_sent_twice(dm, chat):
    chat.troubles = ["lost", ConnectionError("not arrived"), None]
    dm.door.say("one", source="1")
    dm.door.say("two", source="2")
    await _all_sent(dm)
    assert _bot(chat) == ["Ruby: one", "Ruby: two"]


async def test_a_crash_between_sending_and_noting_it(dm, chat):
    place = dm.door.record.places[0]
    after = place.seen
    dm.door.say("one " * 40 + "\n\n" + "p " * 95, source="1")
    await _all_sent(dm)
    assert len(_bot(chat)) == 2
    await dm.leave()
    place.sent, place.parts = 0, 1
    place.sending = {"seq": 1, "part": 1, "after": after}
    dm.door.record.save()
    await dm.enter()
    await _all_sent(dm)
    assert len(_bot(chat)) == 2


async def test_not_now_waits_for_the_next_word_from_there(dm, chat):
    chat.troubles = [NotNow(), None]
    dm.door.say("later", source="1")
    await until(lambda: not chat.troubles or len(chat.troubles) == 1)
    assert _bot(chat) == []
    dm.write("dm", "ann", "are you there?")
    await until(lambda: _bot(chat) == ["Ruby: later"])
    chat.troubles = [NotNow(again_in=0.05)]
    dm.door.say("soon", source="2")
    await until(lambda: "Ruby: soon" in _bot(chat))


async def test_anybody_there_opens_the_way(dm, chat):
    dm.write("#work", "ann", "hi", to_bot=True)
    await until(lambda: len(dm.door.record.places) == 2)
    dm.finish()
    chat.troubles = [NotNow()]
    dm.door.say("late answer", source="1", to=[dm.door.find("#work").key])
    await until(lambda: not chat.troubles)
    assert "Ruby: late answer" not in chat.texts("#work")
    dm.write("#work", "eve", "somebody who is not heard")
    await until(lambda: "Ruby: late answer" in chat.texts("#work"))


async def test_without_a_history_it_is_sent_again(dm, chat, monkeypatch):
    monkeypatch.setattr(FakeChatApp, "history", ChatApp.history)
    chat.troubles = ["lost"]
    dm.door.say("answer", source="1")
    await until(lambda: chat.texts("dm").count("Ruby: answer") == 2)


async def test_a_refusal_is_shown_and_goes_away(dm, chat):
    chat.troubles = [
        ChatRefused("No right.", "Allow it.", key="right", values={"in": "Home"})
    ]
    dm.door.say("one", source="1")
    place = dm.door.record.places[0]
    await until(lambda: dm.door.problem_of(place))
    assert dm.door.show()[0]["places"][0]["problem"] == {
        "text": "No right. Allow it.",
        "key": "right",
        "values": {"in": "Home"},
    }
    dm.door.say("two", source="2")
    await _all_sent(dm)
    assert _bot(chat) == ["Ruby: one", "Ruby: two"]
    assert dm.door.problem_of(place) is None


async def test_a_message_that_is_never_taken_holds_up_nothing(dm, chat):
    chat.troubles = [MessageRefused("Blocked by the server's rules.")]
    dm.door.say("bad", source="1")
    dm.door.say("good", source="2")
    await until(lambda: "Ruby: good" in chat.texts("dm"))
    assert "Ruby: bad" not in chat.texts("dm")
    assert [text for text in chat.texts("dm") if "A message was not" in text]
    assert "good" in chat.texts("dm")[-1], "the notice stands where the message was"


async def test_one_place_in_trouble_does_not_stop_the_other(dm, chat):
    dm.write("#work", "ann", "hi", to_bot=True)
    await until(lambda: len(dm.door.record.places) == 2)
    work = dm.door.find("#work")
    chat.troubles = [ChatRefused("no")]
    dm.door.say("for work", source="1", to=[work.key])
    await until(lambda: dm.door.problem_of(work))
    dm.door.say("for me", source="2")
    await until(lambda: "Ruby: for me" in _bot(chat))
    assert _bot(chat, "#work") == []


async def test_only_one_part_of_a_long_text_rings(dm, chat):
    dm.door.say("\n\n".join(["p " * 60] * 3), source="1")
    await _all_sent(dm)
    assert [m.quiet for m in chat.sent.values()] == [True, True, False]
