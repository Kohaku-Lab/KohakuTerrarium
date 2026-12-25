"""``PhoneScreen``: what a phone shows, and what each step tells it."""

import asyncio
import io

import pytest
from PIL import Image

from kohakuterrarium.computer.android import screen as screen_module
from kohakuterrarium.computer.errors import (
    ScreenError,
    ScreenLostError,
    StepUnsureError,
)
from kohakuterrarium.computer.places.protocol import Desk, Screen

DOWN, UP, MOVE = 0, 1, 2


@pytest.fixture
async def screen(place, android):
    await place.set_up(lambda stage: None)
    screen = await place.open(Desk("s1", "alice"))
    android.phone.told.clear()
    android.phone.said.clear()
    yield screen
    await screen.close()


def opened(data: bytes) -> Image.Image:
    return Image.open(io.BytesIO(data)).convert("RGB")


async def told(android, count: int) -> list[tuple]:
    """What the phone was told, once it has ``count`` messages and gets no more."""
    before = -1
    for _ in range(200):
        now = len(android.phone.told)
        if now >= count and now == before:
            break
        before = now
        await asyncio.sleep(0.03)
    return android.phone.told


async def test_pictures_are_the_pixels_of_the_phone(screen, android):
    assert isinstance(screen, Screen) and screen.size == (72, 160)
    android.phone.paint((10, 20, 19, 29), "red")
    whole = opened(await screen.picture())
    assert whole.size == (72, 160) and whole.getpixel((15, 25)) == (255, 0, 0)
    part = opened(await screen.picture((10, 20, 10, 10)))
    assert part.size == (10, 10) and part.getpixel((0, 0)) == (255, 0, 0)
    assert await screen.view() is not None
    assert await screen.view() is None
    assert await screen.view(fresh=True) is not None
    android.phone.paint((0, 0, 9, 9), "blue")
    assert opened(await screen.view()).getpixel((4, 4))[2] > 200


async def test_a_turned_phone_has_another_size(screen, android):
    android.phone.image = Image.new("RGB", (160, 72), "white")
    await screen.picture()
    assert screen.size == (160, 72)
    await screen.perform({"do": "down", "x": 150, "y": 5})
    assert (await told(android, 1))[0] == ("touch", DOWN, 150, 5, (160, 72))


async def test_the_activity_and_what_lies_over_it_are_the_windows(screen, android):
    (window,) = await screen.windows()
    assert (window.title, window.active) == ("launcher/launcher.Main", True)
    android.phone.front = "NotificationShade"
    under, over = await screen.windows()
    assert (over.title, over.active, under.active) == ("NotificationShade", True, False)
    android.phone.front = "PopupWindow:1a2b"
    assert [one.title for one in await screen.windows()] == ["launcher/launcher.Main"]


async def test_words_come_with_their_boxes(screen, android):
    android.phone.words = [("Search", (0, 0, 40, 20)), ("Wi-Fi", (0, 100, 40, 120))]
    first, second = await screen.words()
    assert (first.text, second.text, second.center) == ("Search", "Wi-Fi", (20, 110))
    assert [one.text for one in await screen.words((0, 90, 72, 40))] == ["Wi-Fi"]
    android.phone.moving = True
    with pytest.raises(ScreenError, match="keeps moving"):
        await screen.words()


@pytest.mark.parametrize(
    "step, actions, ends",
    [
        ({"do": "click", "x": 5, "y": 6}, [DOWN, UP], (5, 6)),
        ({"do": "click", "x": 5, "y": 6, "count": 2}, [DOWN, UP, DOWN, UP], (5, 6)),
        ({"do": "down", "x": 1, "y": 2}, [DOWN], (1, 2)),
        ({"do": "move", "x": 1, "y": 2}, [], None),
    ],
)
async def test_a_click_is_a_tap(screen, android, step, actions, ends):
    await screen.perform(step)
    messages = await told(android, len(actions))
    assert [message[1] for message in messages] == actions
    if ends:
        assert messages[-1][2:4] == ends


async def test_a_right_click_stays_for_a_while(screen, monkeypatch, android):
    waits = []
    sleep = screen_module.asyncio.sleep

    async def note(seconds):
        waits.append(seconds)
        await sleep(0)

    monkeypatch.setattr(screen_module.asyncio, "sleep", note)
    await screen.perform({"do": "click", "x": 5, "y": 6, "button": "right"})
    assert max(waits) >= 0.5


async def test_a_drag_goes_through_its_points_with_the_finger_down(screen, android):
    path = [[10, 10], [60, 10], [60, 150]]
    await screen.perform({"do": "drag", "path": path, "ms": 60})
    messages = await told(android, 6)
    assert messages[0][1:4] == (DOWN, 10, 10) and messages[-1][1:4] == (UP, 60, 150)
    between = messages[1:-1]
    assert {message[1] for message in between} == {MOVE}
    assert (60, 10) in [message[2:4] for message in between]


async def test_the_wheel_turns_down_for_more_below(screen, android):
    await screen.perform({"do": "scroll", "x": 30, "y": 40, "dy": 4})
    ((_, x, y, dx, dy),) = await told(android, 1)
    # Android's wheel is negative towards the end of a list
    assert (x, y, dx) == (30, 40, 0) and dy < 0


async def test_keys_of_a_phone_and_of_a_keyboard(screen, android):
    await screen.perform({"do": "key", "keys": "back"})
    await screen.perform({"do": "key", "keys": "ctrl+a"})
    messages = await told(android, 6)
    assert [message[1:3] for message in messages] == [
        *((DOWN, 4), (UP, 4)),
        *((DOWN, 113), (DOWN, 29), (UP, 29), (UP, 113)),
    ]
    assert messages[3][3] & 0x1000, "a is pressed with ctrl"
    with pytest.raises(ScreenError, match="no key 'hyper'"):
        await screen.perform({"do": "key", "keys": "hyper"})


async def test_what_no_keyboard_has_is_pasted(screen, android):
    await screen.perform({"do": "type", "text": "ab c"})
    assert not [said for said in android.phone.said if "ClipboardOverlay" in said]
    await screen.perform({"do": "type", "text": "測試\nok"})
    messages = await told(android, 5)
    assert [message for message in messages if message[0] != "key"] == [
        ("text", "ab c"),
        ("paste", "測試", True),
        ("text", "ok"),
    ]
    assert messages[2][:3] == ("key", DOWN, 66)
    # the card Android shows after a paste is closed
    assert "ClipboardOverlay" in android.phone.said[-1]


TYPED = {"do": "type", "text": "ab"}
PRESSED = {"do": "key", "keys": "space"}


@pytest.mark.parametrize(
    ("step", "field", "draws", "says"),
    [
        (TYPED, True, True, None),
        (TYPED, True, False, "typed, but nothing was seen to change"),
        (TYPED, False, False, screen_module.NO_FIELD),
        # a game takes it all the same
        (TYPED, False, True, screen_module.AS_KEYS),
        (PRESSED, True, True, None),
        (PRESSED, True, False, "space was pressed, but nothing was seen to change"),
    ],
)
async def test_what_shows_no_effect_is_told(
    screen, android, monkeypatch, step, field, draws, says
):
    for name in ("effect.TYPED_S", "effect.PRESSED_S", "PHONE_S"):
        monkeypatch.setattr(f"{screen_module.__name__}.{name}", 0.02)
    android.phone.field = field
    if draws:
        android.phone.draws = lambda: android.phone.paint((10, 10, 30, 40), "red")
    note = await screen.perform(step)
    assert note["text"].startswith(says) if says else note is None


async def test_scripts_run_in_the_shell_of_the_phone(screen, android):
    android.phone.scripts = {"fails": (3, "oh"), "endless": (-1, "begin")}
    run = {"do": "run", "code": "echo 'a'", "timeout": 60}
    assert await screen.perform(run) == {"exit": 0, "text": "", "cut": False}
    assert "cd /sdcard" in android.phone.said[-1]
    done = await screen.perform({"do": "run", "code": "fails", "timeout": 60})
    assert (done["exit"], done["text"]) == (3, "oh")
    late = await screen.perform({"do": "run", "code": "endless", "timeout": 0.2})
    assert (late["exit"], late["text"]) == (None, "begin")
    with pytest.raises(ScreenError, match="no Python"):
        await screen.perform(
            {"do": "run", "code": "1", "language": "python", "timeout": 60}
        )


async def test_a_long_output_keeps_its_end(screen, android):
    android.phone.scripts = {"long": (0, "x" * 30_000 + "end")}
    done = await screen.perform({"do": "run", "code": "long", "timeout": 60})
    assert done["cut"] and done["text"].endswith("end")
    assert len(done["text"]) == screen_module.OUTPUT_BYTES


async def test_a_dropped_connection_is_made_again(screen, android):
    android.phone.drop(away=2)
    await screen.picture()
    await screen.perform({"do": "click", "x": 5, "y": 6})
    assert screen.alive and len(await told(android, 2)) == 2
    # also without anybody asking for something
    android.phone.drop()
    await asyncio.sleep(0.1)
    assert screen.alive


async def test_an_answer_that_breaks_off_is_asked_for_again(screen, android):
    android.phone.broken = 1
    assert opened(await screen.picture()).size == (72, 160)
    android.phone.broken = 99
    with pytest.raises(ScreenError, match="again and again"):
        await screen.picture()
    android.phone.broken = 0


async def test_a_step_that_was_cut_off_is_not_done_twice(screen, android):
    android.phone.mute = True
    with pytest.raises(ScreenError, match="look at what came of it") as fault:
        await screen.perform({"do": "type", "text": "測試"})
    assert not isinstance(fault.value, ScreenLostError) and screen.alive
    android.phone.mute = False
    await screen.perform({"do": "type", "text": "ok"})
    assert await told(android, 2) == [("paste", "測試", True), ("text", "ok")]


async def test_a_step_waits_for_the_connection_and_is_sent_once(screen, android):
    android.phone.drop(away=3)
    while not screen.away:
        await asyncio.sleep(0)
    await screen.perform({"do": "click", "x": 5, "y": 6})
    assert not screen.away and len(await told(android, 2)) == 2


async def test_a_finger_lifted_by_a_lost_connection_is_told(screen, android):
    await screen.perform({"do": "down", "x": 5, "y": 6})
    android.phone.drop()
    await asyncio.sleep(0.1)
    with pytest.raises(StepUnsureError):
        await screen.perform({"do": "up", "x": 50, "y": 60})
    await screen.perform({"do": "click", "x": 7, "y": 8})
    await screen.perform({"do": "down", "x": 5, "y": 6})
    android.phone.drop()
    await asyncio.sleep(0.1)
    await screen.let_go()
    await screen.perform({"do": "click", "x": 7, "y": 8})


async def test_a_tap_into_a_connection_that_is_just_ending_is_told(screen, android):
    android.phone.drop()
    with pytest.raises(StepUnsureError):
        await screen.perform({"do": "click", "x": 5, "y": 6})


async def test_letting_go_lifts_the_finger_and_the_keys(screen, android):
    await screen.perform({"do": "down", "x": 1, "y": 2})
    await screen.perform({"do": "keys_down", "keys": "shift"})
    await screen.let_go()
    messages = await told(android, 4)
    assert messages[2][:2] == ("touch", UP) and messages[3][:3] == ("key", UP, 59)
    await screen.let_go()
    assert len(android.phone.told) == 4


async def test_files_are_looked_up_in_the_phone(screen, android):
    android.phone.files["/sdcard/a b.txt"] = b""
    assert await screen.exists("/sdcard/a b.txt")
    assert not await screen.exists("/sdcard/other")
