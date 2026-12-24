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


class FakeDevices:
    size = (1200, 800)

    def __init__(self, api) -> None:
        self.api, self.said, self.at = api, [], (0, 0)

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

    def character(self, char):
        self.said.append(char)

    def code_of(self, name):
        return {"ctrl": 1, "s": 2, "enter": 3, "plus": 4}.get(name, 0)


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
    assert devices.said == [("move", 10, 10), ("left", True), ("left", False), "a"]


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
    hand.do(do="type", text="琥\n", ms=0)
    assert devices.said == ["琥", (3, True), (3, False)]
    with pytest.raises(HandError, match="no key 'nokey'"):
        hand.do(do="key", keys="ctrl+nokey")
    assert split("ctrl++") == ["ctrl", "plus"]
    assert split("+") == ["plus"]
    assert split("ctrl+shift+s") == ["ctrl", "shift", "s"]
