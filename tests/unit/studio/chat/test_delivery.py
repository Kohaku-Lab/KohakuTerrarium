"""``studio/chat/delivery.py``: every message arrives once and in order."""

import asyncio
import json
import time

import pytest

from kohakuterrarium.modules.chat_app.abilities import STREAM
from kohakuterrarium.modules.chat_app.base import (
    ChatApp,
    ChatRefused,
    MessageRefused,
    NotNow,
)
from kohakuterrarium.testing.chat_app import FakeChatApp

from tests.helpers.managers.fake_chat import until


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
    assert _bot(chat) == ["Ruby: one\n\ntwo"]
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


CLOSED = {"key": "window", "values": {"app": "Fake"}}


async def test_what_waited_goes_out_together(dm, chat):
    """An app may take only a few messages once somebody has written again."""
    chat.troubles = [NotNow("Only after you wrote.", **CLOSED)] * 4
    dm.door.say("one", source="1")
    place = dm.door.record.places[0]
    outcome = await dm.door.outcome(place)
    assert "waits in KT" in outcome and "Only after you wrote." in outcome
    dm.door.say("two", source="2")
    dm.door.say("", source="3", files=[__file__])
    dm.door.say("three", source="4")
    await until(lambda: not chat.troubles or len(chat.troubles) < 3)
    why = {"text": "Only after you wrote.", **CLOSED}
    shown = dm.door.show()[0]["places"][0]
    assert (shown["problem"], shown["waits"]) == (None, {"count": 4, "why": why})
    chat.troubles = []
    chat.opens("dm")
    await _all_sent(dm)
    assert _bot(chat) == ["Ruby: one\n\ntwo", "Ruby: ", "Ruby: three"]
    assert dm.door.show()[0]["places"][0]["waits"] is None
    assert await dm.door.outcome(place) == ""


async def test_what_waited_outlives_kt_and_says_when_it_was_written(dm, chat):
    chat.troubles = [NotNow()]
    dm.door.say("old news", source="1")
    await dm.door.outcome(dm.door.record.places[0])
    await dm.leave()
    outbox = dm.folder / "outbox.jsonl"
    rows = [json.loads(line) for line in outbox.read_text("utf-8").splitlines()]
    rows[-1]["at"] -= 7200
    outbox.write_text("".join(json.dumps(row) + "\n" for row in rows), "utf-8")
    await dm.enter()
    dm.door.say("fresh", source="2")
    await _all_sent(dm)
    written = time.strftime("%m-%d %H:%M", time.localtime(rows[-1]["at"]))
    assert _bot(chat) == [f"Ruby: [{written}] old news\n\nfresh"]


async def test_one_of_several_is_refused_alone(dm, chat):
    chat.troubles = [NotNow()]
    dm.door.say("one", source="1")
    place = dm.door.record.places[0]
    await dm.door.outcome(place)
    chat.troubles = [MessageRefused("no"), None, MessageRefused("never")]
    dm.door.say("two", source="2")
    assert await dm.door.outcome(place) == "dm did not take it: never"
    await _all_sent(dm)
    assert _bot(chat)[0] == "Ruby: one" and "two" not in str(_bot(chat))


async def test_the_last_words_from_there_go_along(dm, chat):
    """For an app in which an answer has to name what it answers."""
    asked = dm.write("dm", "ann", "and?")
    await until(lambda: len(dm.listener.heard) == 2)
    dm.door.say("yes", source="1")
    await _all_sent(dm)
    sent = chat.sent[chat.messages["dm"][-1].id]
    assert sent.last == asked.id and abs(sent.last_at - time.time()) < 60


async def test_the_app_knows_what_else_waits(dm, chat):
    """For one that takes a last message: whether that is worth it, and what to add."""
    chat.troubles = [NotNow()] * 2
    seen = []
    take = chat.take

    def taking(app, there, message):
        seen.append((message.text, message.interim, bool(message.if_last)))
        return take(app, there, message)

    chat.take = taking
    dm.door.say("I look.", source="1", quiet=True)
    await until(lambda: len(seen) == 1)
    dm.door.say("The answer.", source="2")
    await until(lambda: len(seen) == 2)
    dm.door.say("p " * 90, source="3")
    await _all_sent(dm)
    assert seen == [
        ("I look.", True, False),
        ("I look.\n\nThe answer.", False, False),
        ("I look.\n\nThe answer.", False, True),
        (("p " * 90).strip(), False, False),
    ]


# An answer that is seen while it is written

STORY = "Once upon a time there was a jar, and in it lived a small dragon."


@pytest.fixture
def grows(dm, chat, monkeypatch):
    """The app can show an answer growing; a function that writes one so far."""
    monkeypatch.setattr(FakeChatApp, "can", FakeChatApp.can | {STREAM})

    async def write(text, shown=None):
        dm.door.writes(text)
        shown = text if shown is None else shown
        await until(lambda: f"Ruby: {shown}" in chat.texts("dm"))

    return write


async def test_an_answer_grows_and_is_one_message(dm, chat, grows):
    await grows(STORY[:20])
    await grows(STORY[:40])
    dm.door.say("sent on the way", source="1")
    await until(lambda: "Ruby: sent on the way" in chat.texts("dm"))
    dm.door.say(STORY, source="2")
    await _all_sent(dm)
    dm.door.wrote()
    assert _bot(chat) == [f"Ruby: {STORY}", "Ruby: sent on the way"]
    await grows("And then it slept for a day.")
    assert len(_bot(chat)) == 3, "the next one is a message of its own"


async def test_an_answer_that_grows_too_long(dm, chat, grows):
    story = " ".join(f"{STORY} ({n})" for n in range(5))
    await grows(story[:139])
    dm.door.writes(story[:190])
    dm.door.say(story, source="1")
    await _all_sent(dm)
    parts = [text.removeprefix("Ruby: ") for text in _bot(chat)]
    assert " ".join(parts) == story and max(map(len, parts)) <= 200


@pytest.mark.parametrize("before", ["", STORY[:20]], ids=["at once", "it grew"])
async def test_the_next_answer_begins_while_one_is_still_sent(
    dm, chat, grows, monkeypatch, before
):
    """The app is slow to say that it has the first one; the second is shown all the same."""
    if before:
        await grows(before)
    answered, send = asyncio.Event(), FakeChatApp.send

    async def slowly(self, place, message, key):
        found = await send(self, place, message, key)
        await answered.wait()
        return found

    monkeypatch.setattr(FakeChatApp, "send", slowly)
    dm.door.say(STORY, source="1")
    await until(lambda: _bot(chat) == [f"Ruby: {STORY}"])
    dm.door.writes("And then it slept for a day.")
    answered.set()
    await until(lambda: "Ruby: And then it slept for a day." in chat.texts("dm"))
    assert len(_bot(chat)) == 2


async def test_an_answer_that_breaks_off(dm, chat, grows):
    """The user stops it, or KT ends: what is shown is ended, not left growing."""
    await grows(STORY[:30].strip())
    dm.door.wrote()
    dm.door.say("stopped", source="0")
    ended = chat.messages["dm"][-1].id
    await until(lambda: "Ruby: stopped" in chat.texts("dm"))
    assert chat.sent[ended].draft, "it ended before anything came after it"
    await grows(STORY[:20])
    await dm.leave()
    assert chat.sent[chat.messages["dm"][-1].id].draft
    await dm.enter()
    dm.door.say(STORY, source="1")
    await _all_sent(dm)
    assert _bot(chat)[-1] == f"Ruby: {STORY}"


@pytest.mark.parametrize("fault", [ChatRefused("no"), ConnectionError("cut"), None])
async def test_an_app_that_shows_no_more(dm, chat, grows, monkeypatch, fault):
    """The whole answer arrives in any case."""
    await grows(STORY[:20])

    async def write(self, place, message, draft=""):
        if fault:
            raise fault
        return ""

    monkeypatch.setattr(FakeChatApp, "write", write)
    dm.door.writes(STORY[:40])
    dm.door.say(STORY, source="1")
    await _all_sent(dm)
    assert _bot(chat)[-1] == f"Ruby: {STORY}"


async def test_nothing_grows_where_typing_is_hidden_or_something_waits(dm, chat, grows):
    place = dm.door.record.places[0]
    chat.troubles = [NotNow()]
    dm.door.say("before it", source="1")
    await dm.door.outcome(place)
    dm.door.writes(STORY[:30])
    dm.door.change_place(place.key, {"shows_typing": False})
    dm.door.writes(STORY[:40])
    chat.opens("dm")
    dm.door.say(STORY, source="2")
    await _all_sent(dm)
    assert chat.grown == {}
