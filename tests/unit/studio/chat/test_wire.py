"""``studio/chat/wire.py``: who is heard, and what is caught up."""

import asyncio

from kohakuterrarium.modules.chat_app import Connected
from kohakuterrarium.studio.chat import door
from kohakuterrarium.studio.chat.wire import Wire
from kohakuterrarium.testing.chat_app import FakeChatApp

from tests.helpers.managers.fake_chat import until
from tests.unit.studio.chat.conftest import collect


async def _linked(house, *places):
    link = await house.link()
    for place in places:
        house.write(place, "ann", "first", to_bot=True)
    await until(lambda: len(house.listener.heard) == len(places))
    house.finish()
    house.listener.heard.clear()
    return link


async def _heard(house, count):
    await until(lambda: len(house.listener.heard) >= count)
    return house.listener.heard


async def test_only_the_owner_links_a_place_and_only_on_purpose(house, chat):
    await house.link()
    house.write("dm", "eve", "hi")
    house.write("#work", "eve", "bot!", to_bot=True)
    house.write("#work", "ann", "not to the bot")
    house.write("#work", "ann", "a program", to_bot=True, automatic=True)
    house.write("dm", "ann", "hi")
    assert (await _heard(house, 1)) == [("dm", ["hi"], False)]
    assert [place.id for place in house.door.record.places] == ["dm"]


async def test_who_is_heard_in_a_group(house, chat):
    await _linked(house, "#work")
    (place,) = house.door.record.places
    house.write("#work", "eve", "1")
    house.write("#work", "ann", "2")
    assert (await _heard(house, 1))[-1][1] == ["2"]
    house.door.change_place(place.key, {"everybody": True})
    house.write("#work", "eve", "3")
    house.write("#work", "robot", "4", automatic=True)
    assert (await _heard(house, 2))[-1][1] == ["3"]
    house.door.change_place(place.key, {"kind": "mine"})
    house.write("#work", "eve", "5")
    house.write("#work", "ann", "6")
    assert (await _heard(house, 3))[-1][1] == ["6"], "in one's own place only the list"


async def test_what_was_missed_is_read_once(house, chat):
    await _linked(house, "dm")
    await house.leave()
    for text in ("a", "b"):
        house.write("dm", "ann", text)
    house.write("dm", "eve", "c")
    await house.enter()
    assert (await _heard(house, 1)) == [("dm", ["a", "b"], False)]
    house.finish()
    chat.cut()
    house.write("dm", "ann", "d")
    assert (await _heard(house, 2))[1:] == [("dm", ["d"], False)]
    house.finish()
    await until(lambda: chat.online)
    chat.cut()
    await until(lambda: chat.online)
    house.write("dm", "ann", "e")
    assert (await _heard(house, 3))[2:] == [("dm", ["e"], False)]


async def test_a_history_that_fails_is_read_later(house, chat, monkeypatch):
    monkeypatch.setattr("kohakuterrarium.studio.chat.wire.CATCH_UP_AGAIN_S", 0.05)
    await _linked(house, "dm")
    await house.leave()
    house.write("dm", "ann", "missed")
    messages, chat.messages = chat.messages, {}
    await house.enter()
    await until(lambda: chat.online)
    chat.messages = messages
    assert (await _heard(house, 1)) == [("dm", ["missed"], False)]


async def test_a_live_message_does_not_hide_what_was_missed(house, chat, monkeypatch):
    monkeypatch.setattr("kohakuterrarium.studio.chat.wire.CATCH_UP_AGAIN_S", 0.3)
    await _linked(house, "dm")
    await house.leave()
    house.write("dm", "ann", "missed")
    history, broken = FakeChatApp.history, [ConnectionError("away")]

    async def history_later(self, place, after):
        if broken:
            raise broken.pop()
        return await history(self, place, after)

    monkeypatch.setattr(FakeChatApp, "history", history_later)
    await house.enter()
    await until(lambda: not broken)
    last = house.write("dm", "ann", "live")
    await until(lambda: sum(len(t) for _, t, _ in house.listener.heard) == 2)
    assert house.door.record.places[0].seen == last.id


async def test_corrections(house, chat, monkeypatch):
    await _linked(house, "dm")
    collect(monkeypatch, 0.3)
    message = house.write("dm", "ann", "teh")
    await until(lambda: house.door.record.heard)
    chat.edit(message, "the")
    assert (await _heard(house, 1))[-1][1] == ["the"], "not given yet: just corrected"
    house.finish()
    known = chat.messages["dm"][-1]
    chat.edit(known, "the")
    chat.edit(known, "that")
    assert (await _heard(house, 2))[-1][1] == ["(corrected) that"]
    assert len(house.listener.heard) == 2
    stranger = house.write("dm", "eve", "x")
    chat.edit(stranger, "y")
    house.finish()
    house.write("dm", "ann", "next")
    assert (await _heard(house, 3))[-1][1] == ["next"]


async def test_files_are_stored_at_once(house, chat):
    await _linked(house, "dm")
    files = {"../a b.txt": b"one", "con:.txt": b"two"}
    house.write("dm", "ann", "look", files=files)
    await until(lambda: house.door.record.heard)
    (message,) = house.door.record.heard[0].messages
    stored = [file["path"] for file in message["files"]]
    assert [open(path, "rb").read() for path in stored] == [b"one", b"two"]
    assert all(str(house.folder / "files") in path for path in stored)
    chat.messages["dm"].clear()

    async def broken(self, file):
        raise ConnectionError("gone")

    house.finish()
    await _heard(house, 1)
    app = next(iter(house.door._wires.values())).app
    app.fetch = broken.__get__(app)
    house.write("dm", "ann", "and this", files={"c.txt": b"3"})
    await _heard(house, 2)
    assert house.door.record.heard[-1].messages[0]["files"] == [
        {"name": "c.txt", "path": ""}
    ]


async def test_two_creatures_with_one_bot(house, chat, tmp_path):
    other = type(house)(tmp_path / "other", chat)
    await other.enter()
    await _linked(house, "dm")
    await other.link()
    house.write("dm", "ann", "both?")
    await _heard(house, 1)
    await _heard(other, 1)
    assert len(chat.online) == 1, "one connection for one bot"
    other.finish()
    other.door.say("Only I.", source="1")
    await until(lambda: "Ruby: Only I." in chat.texts("dm"))
    house.write("dm", "ann", "next")
    assert (await _heard(house, 2))[1][1] == ["next"], "the other one is not heard"
    await other.leave()
    assert len(chat.online) == 1
    assert isinstance(next(iter(house.door._wires.values())), Wire)


async def test_who_sends_the_code_is_the_owner(house, chat):
    chat.bot("token-2", "Opal", "")
    link = await house.link("token-2")
    pair = house.door.show()[0]["pair"]
    assert pair["url"] == f"https://fake/start?code={pair['code']}"
    house.write("dm", "eve", "hi")
    house.write("dm", "eve", "x" + pair["code"][1:])
    house.write("dm", "robot", pair["code"], automatic=True)
    house.write("dm", "ann", pair["code"])
    await until(lambda: "Opal: ✅ Connected to KohakuTerrarium." in chat.texts("dm"))
    assert (link.owner_id, house.listener.heard) == ("ann", [])
    house.write("dm", "eve", pair["code"])
    house.write("dm", "ann", "hi")
    assert (await _heard(house, 1)) == [("dm", ["hi"], False)]
    house.finish()
    await house.door.check_link(link.id)
    assert (link.owner_id, house.door.show()[0]["pair"]) == ("ann", None)


async def test_the_code_with_words_around_it(house, chat):
    chat.bot("token-2", "Opal", "")
    await house.link("token-2")
    code = house.door.show()[0]["pair"]["code"]
    house.write("#work", "ann", f"{code} good morning")
    assert (await _heard(house, 1)) == [("#work", ["good morning"], False)]


async def test_ids_count_in_every_place_for_themselves(house, chat):
    await _linked(house, "dm", "#work")
    for place in ("dm", "#work"):
        chat._next_id = 500
        house.write(place, "ann", f"in {place}")
    heard = await _heard(house, 2)
    assert sorted(texts for _, texts, _ in heard) == [["in #work"], ["in dm"]]


async def test_a_place_that_gets_another_id(house, chat):
    await _linked(house, "#work")
    chat.move("#work", "#work-2")
    house.write("#work-2", "ann", "still here")
    assert (await _heard(house, 1)) == [("#work", ["still here"], False)]
    house.finish()
    (place,) = house.door.record.places
    house.door.say("yes", source="1", to=[place.key])
    await until(lambda: "Ruby: yes" in chat.texts("#work-2"))
    await house.leave()
    house.write("#work-2", "ann", "after the start")
    await house.enter()
    assert (await _heard(house, 2))[1][1] == ["after the start"]


class Post(FakeChatApp):
    """Keeps what is written until the bot has confirmed it, and has no history."""

    confirms = True
    letters, confirmed, slow = [], [], None

    async def receive(self):
        self.chat.online.append(self)
        yield Connected()
        while True:
            for letter in [one for one in self.letters if one not in self.confirmed]:
                yield letter
                self.confirmed.append(letter)
            await asyncio.sleep(0.01)

    async def fetch(self, file):
        await self.slow.wait()
        return b""

    async def history(self, place, after):
        return []


async def test_a_message_is_confirmed_when_it_is_stored(house, chat, monkeypatch):
    monkeypatch.setattr(door, "chat_app_class", lambda name: Post)
    for name, value in (("letters", []), ("confirmed", []), ("slow", asyncio.Event())):
        monkeypatch.setattr(Post, name, value)
    await house.link()
    Post.letters.append(house.write("dm", "ann", "look", files={"a.txt": b""}))
    await until(lambda: house.door.record.places)
    await asyncio.sleep(0.05)
    assert Post.confirmed == [], "its file is still on the way"
    await house.leave()
    assert Post.confirmed == []
    Post.slow.set()
    await house.enter()
    assert (await _heard(house, 1)) == [("dm", ["look"], False)]
    await until(lambda: Post.confirmed == Post.letters)
    # KT dies after storing it, and before the app has heard so.
    await house.leave()
    Post.confirmed.clear()
    await house.enter()
    await until(lambda: Post.confirmed == Post.letters)
    await asyncio.sleep(0.2)
    texts = [texts for _, texts, _ in house.listener.heard]
    assert texts == [["look"], ["look"]], "once more, as it had no answer"
    assert len(house.door.record.heard) == 1


async def test_who_leaves_a_shared_bot_holds_up_nobody(
    house, chat, monkeypatch, tmp_path
):
    monkeypatch.setattr(door, "chat_app_class", lambda name: Post)
    for name, value in (("letters", []), ("confirmed", []), ("slow", asyncio.Event())):
        monkeypatch.setattr(Post, name, value)
    other = type(house)(tmp_path / "other", chat)
    await other.enter()
    await house.link()
    await other.link()
    Post.letters.append(house.write("dm", "ann", "look", files={"a.txt": b""}))
    await until(lambda: other.door.record.places and house.door.record.places)
    await other.leave()
    Post.slow.set()
    await until(lambda: Post.confirmed == Post.letters)


async def test_nothing_that_was_answered_is_heard_again(house, chat, monkeypatch):
    monkeypatch.setattr(door, "chat_app_class", lambda name: Post)
    for name, value in (("letters", []), ("confirmed", []), ("slow", asyncio.Event())):
        monkeypatch.setattr(Post, name, value)
    await house.link()
    for number, text in enumerate(("one", "two"), 1):
        Post.letters.append(house.write("dm", "ann", text))
        await _heard(house, number)
        house.finish()
    await house.leave()
    # The app has not heard that KT has them.
    Post.confirmed.clear()
    await house.enter()
    Post.letters.append(house.write("dm", "ann", "three"))
    texts = [texts for _, texts, _ in await _heard(house, 3)]
    assert texts == [["one"], ["two"], ["three"]]


async def test_a_person_with_another_id_in_every_place(house, chat, monkeypatch):
    """The owner links a group by a code of KT; it is good for one, and not to be guessed."""
    monkeypatch.setattr(FakeChatApp, "ids_differ", True)
    await house.link()
    code = house.door.show()[0]["place_code"]
    house.write("#work", "ann-there", "it is me", to_bot=True)
    house.write("#work", "eve", f"no, me: {code}")
    house.write("#work", "ann-there", f"{code} hello", to_bot=True)
    await until(lambda: house.listener.heard)
    assert house.listener.heard == [("#work", ["hello"], False)]
    house.write("#work", "eve", f"{code} me too", to_bot=True)
    await until(lambda: house.door.show()[0]["places"][0]["passers_by"])
    (row,) = house.door.show()
    assert row["places"][0]["people"] == {"ann-there": "ann-there"}
    assert row["place_code"] not in ("", code)
    house.write("#work", "bo", f"{row['place_code']} hi", to_bot=True)
    await until(lambda: "bo" in house.door.show()[0]["places"][0]["people"])
