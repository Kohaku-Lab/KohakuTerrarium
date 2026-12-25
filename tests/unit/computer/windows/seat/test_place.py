"""The place ``windows.seat``: what it says, what it asks for, and what it never does."""

import sys

import pytest

if sys.platform != "win32":
    pytest.skip("the second seat of Windows", allow_module_level=True)

from kohakuterrarium.computer.errors import PlaceUnavailableError
from kohakuterrarium.computer.places.protocol import CAN_SET_UP, NOT_HERE, READY, Desk
from kohakuterrarium.computer.session import ComputerSession
from kohakuterrarium.computer.windows.seat import allowing, place, sessions
from kohakuterrarium.computer.windows.seat.holder import holder
from kohakuterrarium.computer.windows.seat.holder.holder import Holder
from kohakuterrarium.computer.windows.seat.holder.words import words_in
from kohakuterrarium.computer.windows.seat.place import SeatPlace
from kohakuterrarium.errors import InvalidRequestError


class Windows:
    """The answers of Windows about seats, and what it was asked to do."""

    def __init__(self) -> None:
        self.home, self.session, self.agrees = False, 1, True
        self.allowed = self.signed_in = self.connected = False
        self.asked: list[str] = []

    def is_home(self):
        return self.home

    def own_session(self):
        return self.session

    def is_allowed(self):
        return self.allowed

    def seat_session(self):
        return 7 if self.signed_in else None

    def connected_seat(self):
        return 7 if self.connected else None

    def sign_out(self):
        self.asked.append("sign out")
        self.signed_in = self.connected = False

    async def run_as_administrator(self, command, **_):
        self.asked.append("administrator")
        if not self.agrees:
            raise PlaceUnavailableError("exit code 1")
        self.allowed = not self.allowed
        return ""

    async def connect(self):
        self.asked.append("password")
        self.signed_in = self.connected = True
        return 7


@pytest.fixture
def windows(monkeypatch):
    windows = Windows()
    names = ("is_home", "own_session", "is_allowed", "seat_session", "connected_seat")
    for name in (*names, "sign_out"):
        monkeypatch.setattr(sessions, name, getattr(windows, name))
    monkeypatch.setattr(allowing, "is_allowed", windows.is_allowed)
    monkeypatch.setattr(allowing, "run_command", windows.run_as_administrator)
    monkeypatch.setattr(Holder, "connect", lambda self, needs_click: windows.connect())
    monkeypatch.setattr(place, "runtime_for_here", lambda: None)
    return windows


@pytest.fixture
def seat(tmp_path):
    return SeatPlace(tmp_path / "seat", tmp_path / "words")


@pytest.mark.parametrize(
    ("facts", "status", "reason"),
    [
        ({"home": True}, NOT_HERE, "windows_home"),
        ({"session": 0}, NOT_HERE, "no_desktop"),
        ({}, CAN_SET_UP, "seat_off"),
        ({"allowed": True}, CAN_SET_UP, "seat_closed"),
        ({"allowed": True, "signed_in": True}, CAN_SET_UP, "seat_closed"),
        ({"allowed": True, "connected": True}, READY, ""),
    ],
)
async def test_the_state_says_what_is_missing(windows, seat, facts, status, reason):
    vars(windows).update(facts)
    state = await seat.state()
    assert (state.status, state.reason) == (status, reason)


async def test_the_administrator_is_asked_once_and_the_password_each_time(
    windows, seat
):
    windows.agrees = False
    with pytest.raises(PlaceUnavailableError, match="not agreed"):
        await seat.set_up(lambda stage: None)
    assert windows.asked == ["administrator"]
    assert "not agreed" in (await seat.state()).detail

    windows.agrees, windows.asked = True, []
    await seat.set_up(lambda stage: None)
    assert windows.asked == ["administrator", "password"]
    assert (await seat.state()).status == READY
    windows.signed_in = windows.connected = False
    await seat.set_up(lambda stage: None)
    assert windows.asked == ["administrator", "password", "password"]


@pytest.mark.parametrize(
    ("said", "reason"),
    [
        ("asks\nwith the keyboard\nended 2 0", holder.NOT_OPENED),
        ("asks\nwithout the keyboard\nended 2 0", holder.NOT_OPENED),
        ("connected\nasks\nconnected\nlocked\nended 1 1", holder.LOCKED),
    ],
)
async def test_the_user_learns_why_the_seat_did_not_open(
    monkeypatch, tmp_path, said, reason
):
    script = tmp_path / "holder.ps1"
    script.write_text(
        "param($Said, $Wish, $Title, $Asks)\n"
        f"[IO.File]::WriteAllText($Said, @'\n{said}\n'@)\n",
        "utf-8",
    )
    monkeypatch.setattr(holder, "SCRIPT", script)
    monkeypatch.setattr(sessions, "connected_seat", lambda: None)
    clicks = []
    with pytest.raises(PlaceUnavailableError) as refused:
        await Holder(tmp_path).connect(lambda: clicks.append(1))
    assert str(refused.value) == reason
    assert len(clicks) == said.count("without the keyboard")


async def test_a_creature_never_makes_windows_ask(windows, seat, tmp_path):
    windows.allowed = True
    session = ComputerSession(seat, Desk("s", "painter", tmp_path))
    with pytest.raises(PlaceUnavailableError, match="only the user can open it"):
        await session.look()
    assert windows.asked == []


async def test_only_the_user_ends_it(windows, seat, tmp_path):
    windows.allowed = windows.signed_in = windows.connected = True
    desk = Desk("s", "painter", tmp_path)
    await seat.stop(desk)
    await seat.remove(seat.desk_id(desk))
    assert windows.asked == [] and not seat.features.resets

    await seat.control("open", False)
    assert windows.asked == ["sign out"]
    await seat.clear()
    assert windows.asked == ["sign out", "sign out", "administrator"]
    assert not windows.allowed


async def test_its_controls(windows, seat):
    await seat.control("muted", True)
    shown = await seat.controls()
    assert shown == {"open": False, "muted": True, "cards": []}
    await seat.control("muted", False)
    assert (await seat.controls())["muted"] is False
    for name, value in (("open", True), ("muted", "yes"), ("volume", 3)):
        with pytest.raises(InvalidRequestError):
            await seat.control(name, value)


@pytest.mark.parametrize(
    ("language", "like"),
    [
        *(("zh-TW", "zh-TW"), ("zh-Hant-HK", "zh-TW"), ("zh-CN", "zh-CN")),
        *(("de-AT", "de"), ("ja-JP", "ja"), ("ko-KR", "ko"), ("fr-FR", "en")),
    ],
)
def test_the_question_is_in_the_language_of_windows(language, like):
    assert words_in(language) == words_in(like)
    assert (words_in(language) == words_in("en")) == (like == "en")
