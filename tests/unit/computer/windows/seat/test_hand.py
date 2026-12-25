"""The hand inside the second seat, over a Windows made of plain values."""

import io
import sys
import threading

import pytest
from PIL import Image

if sys.platform != "win32":
    pytest.skip("the hand in the seat of Windows", allow_module_level=True)

from kohakuterrarium.computer.windows.seat.hand.eyes import Eyes
from kohakuterrarium.computer.windows.seat.hand.hand import HandError, SeatHand, split
from tests.helpers.fake_windows import USERS, FakeApi


class Key(tuple):
    """A key by its character, with Shift for a capital."""

    def __new__(cls, char):
        return super().__new__(cls, ("key", char))

    @property
    def held(self):
        return (1,) if self[1].isupper() else ()


class FakeKeyboard:
    """One with the keys of plain letters, or none while an input method takes them."""

    def __init__(self, devices) -> None:
        self._devices, self.takes_keys = devices, True
        self.is_slow = self.in_the_way = False
        self.goes_on = lambda: None

    def __enter__(self):
        self._devices.said.append("letters")
        return self

    def __exit__(self, *_exc) -> None:
        self._devices.said.append("as before")

    def make_plain(self):
        self._devices.said.append("plain")

    def moved_on(self):
        self.goes_on()

    def stroke(self, char):
        takes = self.takes_keys and not self.in_the_way and char.isascii()
        return Key(char) if takes else None


class FakeDevices:
    size = (1200, 800)

    def __init__(self, api) -> None:
        self.api, self.said, self.at = api, [], (0, 0)
        self.letters = FakeKeyboard(self)
        self.arrives = lambda what: None

    def position(self):
        return self.at

    def move(self, x, y):
        self.at = (x, y)
        self.said.append(("move", round(x), round(y)))

    def button(self, name, down):
        self.said.append((name, down))

    def wheel(self, notches, sideways=False):
        self.said.append(("wheel", notches, sideways))

    def key(self, code, down):
        self.said.append((code, down))

    def stroke(self, one):
        self.said.append(one)
        self.arrives(one)

    def character(self, char):
        self.said.append(char)
        self.arrives(char)

    def code_of(self, name):
        return {"ctrl": 1, "s": 2, "enter": 3, "plus": 4, "shift": 5}.get(name, 0)


@pytest.fixture
def seat():
    api = FakeApi()
    api.open(1, "Chat of the user", (0, 0, 400, 300), process=USERS, colour="red")
    api.open(2, "Paint", (500, 100, 600, 500))
    api.front_window = 2
    devices, stop = FakeDevices(api), threading.Event()
    colours = {(0, 0): "red", (500, 100): "white"}

    def grab(box):
        return Image.new("RGB", box[2:], colours[box[:2]])

    eyes = Eyes(devices, lambda image, left, top: [], grab)
    hand = SeatHand(api, devices, eyes, None, None, stop)
    hand.screen = colours
    hand.shows = lambda image: setattr(
        eyes, "_grab", lambda box: image.crop((0, 0, *box[2:]))
    )
    hand.do = lambda **step: hand.answer({"op": "step", "step": step})
    return hand, api, devices, stop


def test_the_whole_seat_is_seen_and_used(seat):
    hand, api, devices, _ = seat
    picture = Image.open(io.BytesIO(hand.answer({"op": "picture"})["data"]))
    assert picture.size == (1200, 800)
    part = hand.answer({"op": "picture", "region": [500, 100, 60, 50]})["data"]
    part = Image.open(io.BytesIO(part))
    assert part.size == (60, 50) and part.getpixel((0, 0)) == (255, 255, 255)

    api.open(3, "Program Manager", (0, 0, 1200, 800), USERS, furniture=True)
    api.open(4, "Hidden", (0, 0, 9, 9), minimised=True)
    windows = hand.answer({"op": "windows"})["windows"]
    # one that started with the sign-in is there like one of the creature's
    assert sorted(w["title"] for w in windows) == ["Chat of the user", "Paint"]
    assert [w["title"] for w in windows if w["active"]] == ["Paint"]

    api.front_window = 1
    hand.do(do="click", x=10, y=10)
    hand.do(do="type", text="a", ms=0)
    assert devices.said[:3] == [("move", 10, 10), ("left", True), ("left", False)]
    assert devices.said[3:] == ["letters", ("key", "a"), "as before"]


def test_a_drag_with_a_key_goes_through_every_point(seat):
    hand, _, devices, _ = seat
    path = [[600, 200], [700, 300], [800, 200]]
    hand.do(do="drag", path=path, button="middle", ms=50, **{"with": "ctrl"})
    said = devices.said
    assert said[:3] == [("move", 600, 200), (1, True), ("middle", True)]
    assert ("move", 700, 300) in said
    assert said[-3:] == [("move", 800, 200), ("middle", False), (1, False)]


def test_the_wheel_has_the_right_direction(seat):
    hand, _, devices, _ = seat
    hand.do(do="scroll", x=600, y=200, dy=2, dx=-1)
    wheel = [said for said in devices.said if said[0] == "wheel"]
    assert wheel == [("wheel", -1, False)] * 2 + [("wheel", -1, True)]


def test_a_view_comes_when_the_screen_or_the_pointer_changed(seat):
    hand, _, devices, _ = seat

    def view(**values):
        return hand.answer({"op": "view", **values})["data"]

    assert view() is not None
    assert view() is None
    assert view(fresh=True) is not None
    devices.at = (300, 300)
    assert view() is not None
    hand.screen[(0, 0)] = "blue"
    assert view() is not None
    # another request ends the wait
    hand.hurried.set()
    assert view(wait=3600) is None


def test_what_is_held_is_let_go(seat):
    hand, _, devices, stop = seat
    hand.do(do="keys_down", keys="ctrl")
    hand.do(do="down", x=600, y=200)
    stop.set()
    with pytest.raises(HandError, match="stopped"):
        hand.do(do="type", text="abc")
    devices.said.clear()
    hand.answer({"op": "let_go"})
    assert devices.said == [("left", False), (1, False)]
    devices.said.clear()
    hand.answer({"op": "let_go"})
    assert devices.said == []


def test_text_and_key_names(seat):
    hand, _, devices, _ = seat
    hand.do(do="type", text="a琥\n", ms=0)
    typed = [("key", "a"), "琥", (3, True), (3, False)]
    assert devices.said == ["letters", *typed, "as before"]
    with pytest.raises(HandError, match="no key 'nokey'"):
        hand.do(do="key", keys="ctrl+nokey")
    assert split("ctrl++") == ["ctrl", "plus"]
    assert split("+") == ["plus"]
    assert split("ctrl+shift+s") == ["ctrl", "shift", "s"]


def test_text_that_had_no_effect_is_told(seat):
    hand, api, devices, _ = seat
    program = Image.new("RGB", (600, 500), "white")
    hand.shows(program)

    def takes_only_keys(what):
        if isinstance(what, tuple):
            x = 10 * len(devices.said)
            program.paste("black", (x, 0, x + 6, 9))

    # one like Blender: keys arrive, a character without a key does not
    devices.arrives = takes_only_keys
    assert hand.do(do="type", text="abc def", ms=0)["note"] is None
    note = hand.do(do="type", text="a琥珀\n", ms=0)["note"]["text"]
    assert "'琥珀'" in note and "clipboard" in note
    # nothing listens: a caret that blinks is not text
    devices.arrives = lambda what: program.paste("black", (0, 0, 2, 20))
    note = hand.do(do="type", text="abc", ms=0)["note"]["text"]
    assert "nothing in the window" in note and "clipboard" not in note
    # spaces alone show nothing in most fields
    assert hand.do(do="type", text="  \n", ms=0)["note"] is None


def test_a_key_for_a_letter_goes_past_the_input_method(seat):
    hand, _, devices, _ = seat
    for keys in ("s", "shift+s"):
        devices.said.clear()
        hand.do(do="key", keys=keys)
        assert devices.said[:2] == ["letters", "plain"]
        assert devices.said[-1] == "as before"
    devices.said.clear()
    hand.do(do="key", keys="ctrl+s")
    assert "plain" not in devices.said


def test_text_goes_without_keys_where_they_would_mean_something_else(seat):
    hand, _, devices, _ = seat
    devices.letters.takes_keys = False
    hand.do(do="type", text="a", ms=0)
    devices.letters.takes_keys = True
    hand.do(do="keys_down", keys="ctrl")
    hand.do(do="type", text="s", ms=0)
    typed = [said for said in devices.said if said in ("a", "s")]
    assert typed == ["a", "s"]
    assert not [said for said in devices.said if said[0] == "key"]


def test_keys_that_are_drawn_late_do_not_pass_for_the_text_after_them(seat):
    hand, _, devices, _ = seat
    program = Image.new("RGB", (600, 500), "white")
    waiting, looks = [], []

    def drawn_at_every_second_look(box):
        looks.append(box)
        if waiting and len(looks) % 2 == 0:
            x = 10 * len(looks)
            waiting.pop(0)
            program.paste("black", (x, 0, x + 6, 9))
        return program.crop((0, 0, *box[2:]))

    hand._eyes = Eyes(devices, None, drawn_at_every_second_look)
    devices.arrives = lambda what: isinstance(what, tuple) and waiting.append(what)
    note = hand.do(do="type", text="ab琥珀", ms=0)["note"]
    assert note is not None and "'琥珀'" in note["text"]


def test_a_shift_that_may_be_late_is_told(seat):
    hand, _, devices, _ = seat
    program = Image.new("RGB", (600, 500), "white")
    hand._eyes = Eyes(devices, None, lambda box: program.crop((0, 0, *box[2:])))
    devices.arrives = lambda what: program.paste("black", (len(devices.said), 0, 90, 9))

    def note(text, is_slow):
        devices.letters.is_slow = is_slow
        program.paste("white", (0, 0, 600, 500))
        return hand.do(do="type", text=text, ms=0)["note"]

    assert "Shift" in note("aB", True)["text"]
    assert note("ab", True) is None
    assert note("aB", False) is None


def test_nothing_is_typed_into_an_input_method_that_would_change_it(seat):
    hand, _, devices, _ = seat
    keyboard = devices.letters
    keyboard.in_the_way = True
    note = hand.do(do="type", text="print(1)", ms=0)["note"]["text"]
    assert note.startswith("not typed:") and "Set-Clipboard" in note
    assert devices.said == ["letters", "as before"]

    # enter goes from a field for text to a part that reads keys
    keyboard.in_the_way, keyboard.takes_keys = False, False
    keyboard.goes_on = lambda: setattr(keyboard, "in_the_way", True)
    note = hand.do(do="type", text="ab\ncd", ms=0)["note"]["text"]
    assert "not typed from 'cd' on" in note
    assert [one for one in devices.said if one in ("a", "b", "c", "d")] == ["a", "b"]
