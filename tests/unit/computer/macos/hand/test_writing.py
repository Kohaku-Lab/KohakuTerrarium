"""Text and an input method that is on: neither the text nor the user's words suffer."""

import threading

import pytest

from kohakuterrarium.computer.behind.hand.driver import Answer
from kohakuterrarium.computer.behind.hand.serving import UserWorksError
from kohakuterrarium.computer.macos.hand import writing
from kohakuterrarium.computer.macos.hand.keys import split_keys, writes
from kohakuterrarium.computer.macos.hand.sight import DeskWindow
from tests.helpers.computer.fake_mac import (
    OURS,
    USERS,
    FakeDriver,
    FakeLetters,
    FakeMac,
    desk_on,
)

WINDOW = DeskWindow(2, OURS, "Paint", 0, 0, 100, 100, 2)


@pytest.fixture
def mac(monkeypatch):
    monkeypatch.setattr(writing, "TAKEN_S", 0.0)
    mac = FakeMac()
    mac.programs[OURS] = "/Applications/Paint.app/Contents/MacOS/Paint"
    return mac


def writer_on(mac, letters):
    _, _, user = desk_on(mac)
    driver = FakeDriver(mac)
    return (
        writing.Writer(mac, user, driver, letters, threading.Event()),
        driver,
        user,
    )


async def test_a_field_that_takes_text_leaves_the_input_method_alone(mac):
    letters = FakeLetters("pinyin")
    writer, driver, _ = writer_on(mac, letters)
    assert (await writer.type(WINDOW, "你好 hello", 0)).ok
    assert driver.texts == {2: "你好 hello"} and letters.was == []


@pytest.mark.parametrize("app", ["Paint", "Terminal"])
async def test_keys_go_past_the_input_method_and_it_comes_back(mac, app):
    mac.programs[OURS] = f"/Applications/{app}.app/Contents/MacOS/{app}"
    if app != "Terminal":
        mac.fields.clear()
    letters = FakeLetters("pinyin")
    writer, driver, _ = writer_on(mac, letters)
    on = []
    driver.effects["type_text"] = lambda window: on.append(letters.name)
    await writer.type(WINDOW, "ls", 0)
    assert on == ["abc"] and letters.name == "pinyin"


async def test_the_keyboard_is_not_switched_while_the_user_types(mac):
    mac.fields.clear()
    letters = FakeLetters("pinyin")
    writer, driver, user = writer_on(mac, letters)
    mac.user_types(USERS, 1)
    user.look()
    with pytest.raises(UserWorksError, match="TextEdit"):
        await writer.type(WINDOW, "ls", 0)
    assert letters.was == [] and driver.did == []
    mac.now += 1.1
    await writer.type(WINDOW, "ls", 0)
    assert driver.texts == {2: "ls"}


async def test_a_long_text_arrives_whole_and_once(mac):
    writer, driver, _ = writer_on(mac, FakeLetters())
    too_much = {"code": writing.TOO_MUCH, "max_chunk_chars": 4}
    cut = {"code": writing.INCOMPLETE, "retry_from_character": 3}
    driver.says["type_text"] = [
        Answer(False, True, "too much", too_much),
        Answer(False, True, "cut", cut),
    ]
    assert (await writer.type(WINDOW, "abcdefghij", 0)).ok
    assert driver.texts == {2: "abcdefghij"}


@pytest.mark.parametrize(
    "keys, held, key, letter",
    [
        ("ctrl+shift+s", ["ctrl", "shift"], "s", False),
        ("Command+Plus", ["cmd"], "+", False),
        ("cmd++", ["cmd"], "+", False),
        ("alt+Enter", ["option"], "return", False),
        ("delete", [], "forward_delete", False),
        ("backspace", [], "backspace", False),
        ("shift+a", ["shift"], "a", True),
    ],
)
def test_names_of_keys(keys, held, key, letter):
    assert split_keys(keys) == (held, key)
    assert writes(held, key) is letter
