"""``studio/chat/door.py``: setting up links and places, and what is kept of them."""

import json
from dataclasses import replace

import pytest

from kohakuterrarium.errors import InvalidRequestError, NotFoundError
from kohakuterrarium.llm.profiles.api_keys import save_api_key, stored_key
from kohakuterrarium.modules.chat_app.base import ChatRefused
from kohakuterrarium.studio.chat import connections
from kohakuterrarium.testing.chat_app import FakeChatApp

from tests.helpers.managers.fake_chat import until


async def _away(_app, *_more):
    raise ConnectionError("no route")


async def test_a_wrong_token_leaves_nothing_behind(house):
    with pytest.raises(ChatRefused, match="Copy it again"):
        await house.door.add_link("fake", "wrong")
    with pytest.raises(ChatRefused, match="computer is online"):
        with pytest.MonkeyPatch.context() as patch:
            patch.setattr(FakeChatApp, "check", _away)
            await house.door.add_link("fake", "token-1")
    with pytest.raises(InvalidRequestError, match="Paste the token"):
        await house.door.add_link("fake", "  ")
    assert not house.door.is_used and house.door.show() == []


async def test_the_token_is_only_in_the_key_store(house, chat):
    link = await house.link(" token-1 ")
    assert stored_key(link.token_name) == "token-1"
    house.write("dm", "ann", "hi")
    await until(lambda: house.listener.heard)
    for path in house.folder.rglob("*"):
        assert path.is_dir() or "token-1" not in path.read_text(encoding="utf-8")
    assert "token-1" not in json.dumps(house.door.show())


async def test_the_same_bot_gets_the_new_token(house, chat):
    link = await house.link()
    chat.bots["token-2"] = chat.bots["token-1"]
    again = await house.door.add_link("fake", "token-2")
    assert again is link and len(house.door.record.links) == 1
    assert stored_key(link.token_name) == "token-2"
    await until(lambda: [app.token for app in chat.online] == ["token-2"])


async def test_what_the_setup_shows(house, chat):
    link = await house.link()
    await until(lambda: house.door.show()[0]["state"] == "connected")
    house.write("dm", "ann", "hi")
    house.write("#work", "ann", "hi", to_bot=True)
    house.write("#work", "eve", "psst", to_bot=True)
    (row,) = await until(
        lambda: [r for r in house.door.show() if len(r["places"]) == 2]
    )
    dm, work = row["places"]
    assert (row["name"], row["owner"], row["problems"]) == ("Ruby", "ann", [])
    assert (dm["address"], dm["kind"], dm["people"]) == ("dm", "mine", {"ann": "ann"})
    assert (work["kind"], work["where"], work["everybody"]) == (
        "group",
        "Office",
        False,
    )
    await until(lambda: house.door.show()[0]["places"][1]["passers_by"])
    assert house.door.show()[0]["places"][1]["passers_by"] == {"eve": "eve"}
    house.door.change_place(work["key"], {"people": {"ann": "ann", "eve": "Eve"}})
    assert house.door.show()[0]["places"][1]["passers_by"] == {}
    assert link.id in work["key"]


async def test_changes_are_taken_whole_or_not_at_all(house, chat):
    await house.link()
    house.write("dm", "ann", "hi")
    (place,) = await until(lambda: house.door.record.places)
    for values in (
        {"kind": "group", "everybody": "yes"},
        {"kind": "secret"},
        {"kind": "group", "people": ["ann"]},
        {"kind": "group", "people": {"ann": 1}},
    ):
        with pytest.raises(InvalidRequestError):
            house.door.change_place(place.key, values)
        assert place.kind == "mine"
    with pytest.raises(NotFoundError):
        house.door.change_place("x/y", {})


async def test_a_place_and_a_link_can_be_forgotten(house, chat):
    link = await house.link()
    house.write("dm", "ann", "hi")
    (place,) = await until(lambda: house.door.record.places)
    await house.door.remove_place(place.key)
    assert house.door.record.places == house.door.record.heard == []
    assert not house.door.say("x", source="1")
    house.write("dm", "ann", "again")
    await until(lambda: house.door.record.places)
    await house.door.remove_link(link.id)
    assert stored_key(link.token_name) == "" and not house.door.is_used
    assert chat.online == [] and connections._open == {}
    with pytest.raises(NotFoundError):
        await house.door.remove_link(link.id)


async def test_delete_takes_the_tokens_along(house, chat):
    link = await house.link()
    await house.leave()
    await house.door.delete()
    assert stored_key(link.token_name) == "" and not house.folder.exists()


async def test_a_token_that_is_gone_is_said(house, chat):
    link = await house.link()
    await house.leave()
    save_api_key(link.token_name, "")
    await house.enter()
    (row,) = house.door.show()
    assert row["state"] == "problem" and row["problems"][0]["key"] == "token_gone"
    assert not house.door.say("x", source="1")


async def test_checking_again_after_the_app_refused(house, chat):
    link = await house.link()
    await until(lambda: chat.online)
    account = chat.bots.pop("token-1")
    chat.cut()
    await until(lambda: house.door.show()[0]["state"] == "problem")
    await until(lambda: "Copy it again" in str(house.door.show()[0]["problems"]))
    chat.bots["token-1"] = account
    await house.door.check_link(link.id)
    await until(lambda: house.door.show()[0]["state"] == "connected", 3)


async def test_places_with_the_same_name(house, chat):
    chat.place("#b", alone=False, where="Home")
    chat.places["#b"] = chat.places["#work"]
    chat.place("#c", alone=False, where="Home")
    chat.places["#c"] = type(chat.places["#c"])("#work", "Home")
    await house.link()
    for place in ("#work", "#c", "#b"):
        house.write(place, "ann", "hi", to_bot=True)
    await until(lambda: len(house.door.record.places) == 3)
    names = [place.address for place in house.door.record.places]
    assert names == ["#work", "#work (Home)", "#work (Office)"]
    assert house.door.find(" #WORK (home)").id == "#c"
    assert house.door.find("#else") is None


async def test_a_pairing_link_the_app_makes(house, chat, monkeypatch):
    chat.bots["token-1"] = replace(chat.bot("token-1", "Ruby", ""), pair_url="")
    chat.pair_link = "https://fake/add?by={code}"
    await house.link()
    pair = house.door.show()[0]["pair"]
    assert pair["url"] == f"https://fake/add?by={pair['code']}"
    chat.bots["token-2"] = replace(chat.bots["token-1"], id="another")
    monkeypatch.setattr(FakeChatApp, "pair_link", _away)
    await house.door.add_link("fake", "token-2")
    pair = house.door.show()[1]["pair"]
    assert pair["code"] and not pair["url"], "the code can be sent by hand"
