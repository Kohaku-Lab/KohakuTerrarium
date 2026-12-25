"""Steps in windows behind the user's own on a Mac, and what is told of them."""

import io
import threading

import pytest
from PIL import Image

from kohakuterrarium.computer.behind.hand.driver import Answer, without_advice
from kohakuterrarium.computer.behind.hand.serving import HandError, UserWorksError
from kohakuterrarium.computer.macos.hand import hand as module
from kohakuterrarium.computer.macos.hand import writing
from kohakuterrarium.computer.macos.hand.hand import Hand
from kohakuterrarium.computer.macos.hand.opening import find as finding
from kohakuterrarium.computer.macos.hand.opening import opener as opening
from kohakuterrarium.computer.macos.hand.sight import (
    BACKGROUND,
    DIALOG,
    OTHER,
    SHEET,
)
from kohakuterrarium.computer.sound.takes import Takes
from tests.helpers.computer.fake_mac import (
    LOST,
    REFUSED,
    USERS,
    FakeDriver,
    FakeLetters,
    FakeMac,
    desk_on,
)

BLUE, RED = (0, 0, 255), (255, 0, 0)


@pytest.fixture
def mac(monkeypatch, tmp_path):
    monkeypatch.setattr(module, "CLEAR_WITHIN_S", 0.05)
    monkeypatch.setattr(module, "ASK_EVERY_S", 0.01)
    monkeypatch.setattr(module.effect, "TYPED_S", 0.02)
    monkeypatch.setattr(module.effect, "PRESSED_S", 0.02)
    monkeypatch.setattr(writing, "TAKEN_S", 0.0)
    monkeypatch.setattr(opening, "WINDOW_S", 0.05)
    monkeypatch.setattr(opening, "ASK_EVERY_S", 0.01)
    mac = FakeMac()
    mac.open(1, USERS, "Letter to the bank", (0, 25, 900, 700), colour="red")
    return mac


@pytest.fixture
def driver(mac):
    return FakeDriver(mac)


@pytest.fixture
def letters():
    return FakeLetters()


@pytest.fixture
def hand(mac, driver, letters):
    desk, owners, user = desk_on(mac)
    stop = threading.Event()

    def script(language, code, timeout, folder, stop):
        mac.programs[600] = "/usr/bin/python3"
        mac.sessions[600] = 599
        owners.sessions.add(599)
        mac.open(61, 600, "Drawing", (10, 30, 200, 100), colour="green")
        return {"exit": 0, "text": code, "cut": False, "waits": False}

    writer = writing.Writer(mac, user, driver, letters, stop)
    opener = opening.Opener(mac, desk, owners, driver, stop)
    read = lambda image, left, top: [
        {"size": image.size, "at": (left, top)}
    ]  # noqa: E731
    ways = (driver, writer, opener, script, read, stop, Takes(None))
    hand = Hand(desk, owners, user, *ways)
    hand.user = user
    return hand


async def step(hand, do, **values):
    return await hand.answer({"op": "step", "step": {"do": do, **values}})


async def picture(hand, region=None) -> Image.Image:
    said = await hand.answer({"op": "picture", "region": region})
    return Image.open(io.BytesIO(said["data"])).convert("RGB")


async def titles(hand) -> list[str]:
    return [w["title"] for w in (await hand.answer({"op": "windows"}))["windows"]]


@pytest.fixture
async def paint(hand, tmp_path):
    """A program of the creature with one window, at (300, 175) on the desk."""
    await step(hand, "open", text=str(_app(tmp_path)))
    return hand


def _app(folder):
    app = folder / "Paint.app"
    app.mkdir(exist_ok=True)
    return app


async def test_a_creature_works_in_its_own_window_and_sees_no_other(paint, mac, driver):
    assert await titles(paint) == ["Untitled"]
    image = await picture(paint)
    assert image.size == (1200, 800)
    assert {colour for _, colour in image.getcolors()} == {BLUE, BACKGROUND}
    assert image.getpixel((300, 175)) == BLUE != image.getpixel((299, 175))

    # the driver counts in pixels of the window, of which a point has two
    await step(paint, "click", x=310, y=195)
    assert driver.did[-1][2] == {"x": 20, "y": 40, "button": "left", "count": 1}
    said = await step(paint, "type", text="Grüße 你好")
    assert said["note"] is None and said["window"] == {
        "title": "Untitled",
        "users": False,
    }
    assert list(driver.texts.values()) == ["Grüße 你好"]
    await step(paint, "menu", text="File > Save As")
    assert driver.did[-1][::2] == ("invoke_menu", {"path": ["File", "Save As"]})
    # the user's window was never touched
    assert {window for _, window, _ in driver.did} <= {0, 5000}


async def test_a_window_of_the_user_is_used_when_asked_for_and_stays_where_it_is(
    hand, mac, driver
):
    mac.change(1, box=(0, 25, 2400, 800))
    assert (await hand.answer({"op": "others"}))["titles"] == ["Letter to the bank"]
    found = (await hand.answer({"op": "show", "title": "letter"}))["found"]
    assert found == {"title": "Letter to the bank", "users": True}
    assert mac.there[1].box == (0, 25, 2400, 800)
    # twice as wide as the desk, so it is drawn at half its size
    image = await picture(hand)
    assert image.getpixel((1199, 399)) == RED != image.getpixel((1199, 401))
    await step(hand, "click", x=100, y=50)
    assert (driver.did[-1][2]["x"], driver.did[-1][2]["y"]) == (400, 200)


async def test_it_waits_while_the_user_works_in_that_window(hand, mac, driver):
    await hand.answer({"op": "show", "title": "letter"})
    mac.now += 5
    mac.user_types(USERS, 1)
    hand.user.look()
    for do in ({"do": "click", "x": 5, "y": 5}, {"do": "type", "text": "x"}):
        with pytest.raises(UserWorksError, match="Letter to the bank"):
            await hand.answer({"op": "step", "step": do})
    assert not [tool for tool, *_ in driver.did if tool in ("click", "type_text")]
    mac.now += 2.1
    await step(hand, "click", x=5, y=5)


async def test_a_dialog_and_a_menu_are_part_of_the_work(paint, mac, driver):
    def opens(window):
        mac.open(701, 500, "", (320, 240, 300, 200), kind=DIALOG, colour="green")

    driver.effects["click"] = opens
    await step(paint, "click", x=310, y=195)
    assert "dialog of Untitled" in await titles(paint)
    del driver.effects["click"]
    await step(paint, "type", text="name")
    assert driver.did[-1][1] == 701
    # a menu under the pointer is seen and clicked, but gets no keys
    mac.open(702, 500, "", (600, 300, 100, 200), kind=OTHER, layer=101)
    await step(paint, "click", x=610, y=280)
    assert driver.did[-1][1] == 702
    await step(paint, "key", keys="escape")
    assert driver.did[-1][1] == 701


async def test_a_shortcut_that_reaches_the_user_is_not_sent(hand, mac, driver):
    with pytest.raises(HandError, match="shortcut of macOS"):
        await hand.answer({"op": "show", "title": "letter"})
        await step(hand, "key", keys="cmd+space")
    # their program holds a second window of theirs
    mac.open(2, USERS, "Diary", (50, 50, 300, 300))
    with pytest.raises(HandError, match="cmd\\+w"):
        await step(hand, "key", keys="cmd+q")
    assert not [tool for tool, *_ in driver.did if tool == "hotkey"]


async def test_its_own_program_may_be_quit(paint, driver):
    await step(paint, "key", keys="cmd+q")
    assert driver.did[-1][::2] == ("hotkey", {"keys": ["cmd", "q"]})


async def test_a_sign_is_pressed_where_the_keyboard_has_it(paint, driver):
    """Calculator takes * from the keyboard alone, and the driver knows no such key."""
    await step(paint, "key", keys="*")
    assert driver.did[-1][::2] == ("hotkey", {"keys": ["shift", "8"]})
    await step(paint, "key", keys="cmd+?")
    assert driver.did[-1][::2] == ("hotkey", {"keys": ["cmd", "shift", "/"]})
    await step(paint, "key", keys="8")
    assert driver.did[-1][::2] == ("press_key", {"key": "8"})
    done = len(driver.did)
    with pytest.raises(HandError, match="`type` step"):
        await step(paint, "key", keys="琥")
    assert "press_key" not in [tool for tool, *_ in driver.did[done:]]


async def test_escape_and_return_answer_a_panel_that_hears_no_keys(paint, mac, driver):
    for key in ("escape", "enter"):
        mac.open(704, 500, "Open", (320, 240, 300, 200), panel=True)
        said = await step(paint, "key", keys=key)
        assert said["note"] is None and await titles(paint) == ["Untitled"]
    assert "press_key" not in [tool for tool, *_ in driver.did]


async def test_a_panel_that_misses_clicks_and_keys_is_used_through_its_parts(
    paint, mac, driver
):
    """Fault: a click chose no file, and a document was saved as Untitled, unsaid."""
    mac.open(704, 500, "Save", (320, 240, 300, 200), panel=True)
    done = len(driver.did)
    await step(paint, "click", x=330, y=230, count=2)
    assert mac.clicked == [(330, 255, 2)]
    await step(paint, "type", text="budget")
    assert mac.name.text == "budget"
    assert "click" not in [tool for tool, *_ in driver.did[done:]]
    # nothing reaches the field: that is said, and nothing is saved under another name
    mac.name.takes = frozenset()
    with pytest.raises(HandError, match="still says 'budget'"):
        await step(paint, "type", text="taxes")
    mac.name.text = ""
    with pytest.raises(HandError, match="cannot be pressed yet"):
        await step(paint, "key", keys="enter")


async def test_a_sheet_is_seen_as_large_as_it_is(paint, mac, driver):
    """Fault: in place of a Save dialog the creature saw its whole window, made small."""
    main = mac.there[mac.mains[500]].box
    box = main[0] + 100, main[1] + 50, 300, 200
    mac.open(705, 500, "", box, kind=SHEET)
    picture = driver.picture

    async def together(process, window, *, aside=False):
        if window != 705:
            return await picture(process, window, aside=aside)
        small = min(300 / main[2], 200 / main[3])
        shown = Image.new("RGB", (300, 200))
        shown.paste("white", (0, 0, round(main[2] * small), round(main[3] * small)))
        corner = round(100 * small), round(50 * small)
        end = round(400 * small), round(250 * small)
        shown.paste("green", (*corner, *end))
        return shown

    driver.picture = together
    data = (await paint.answer({"op": "picture"}))["data"]
    seen = Image.open(io.BytesIO(data)).convert("RGB")
    left, top = box[0] - mac.area[0], box[1] - mac.area[1]
    points = ((8, 8), (290, 8), (150, 100), (8, 190), (290, 190))
    assert {seen.getpixel((left + x, top + y)) for x, y in points} == {(0, 128, 0)}


async def test_a_refusal_names_nothing_a_step_does_not_have(paint, driver):
    said = (
        "Background pixel click is not available for pid 7: its tk toolkit derives click "
        'locations from the pointer. Retry this action with delivery_mode:"foreground"; '
        "Cua Driver will activate the window.\nMore"
    )
    driver.says["click"] = [Answer(False, True, without_advice(said))]
    with pytest.raises(HandError) as failed:
        await step(paint, "click", x=310, y=195)
    assert "derives click locations from the pointer." in str(failed.value)
    assert "foreground" not in str(failed.value)
    said = (
        "Not changed: right-clicking opens a context menu above the user's window. "
        "Use the same command from the app's menu bar (invoke_menu) instead. "
        "If the user agrees, call bring_to_front for it first."
    )
    driver.says["click"] = [Answer(False, True, without_advice(said))]
    with pytest.raises(HandError, match="`menu` step") as failed:
        await step(paint, "click", x=310, y=195, button="right")
    assert "bring_to_front" not in str(failed.value)


async def test_what_came_of_a_step_is_told_as_it_is(paint, mac, driver):
    driver.says["click"] = [REFUSED]
    with pytest.raises(HandError, match="does not take that in the background"):
        await step(paint, "click", x=310, y=195)
    driver.says["click"] = [LOST]
    with pytest.raises(HandError, match="look before you do it again"):
        await step(paint, "click", x=310, y=195)
    # lost, but a window came: it worked
    driver.says["click"] = [LOST]

    async def act(*args, **values):
        mac.open(703, 500, "Colours", (320, 240, 300, 200))
        return LOST

    driver.act = act
    await step(paint, "click", x=310, y=195)
    del driver.act
    said = await step(paint, "key", keys="f5")
    assert "nothing was seen to change" in said["note"]["text"]


async def test_a_script_shows_its_window_and_a_region_is_cut(hand):
    said = await step(hand, "run", code="python3 draw.py", timeout=5)
    assert said["note"]["text"] == "python3 draw.py"
    assert await titles(hand) == ["Drawing"]
    part = await picture(hand, [10, 5, 20, 20])
    assert part.size == (20, 20) and part.getpixel((0, 0)) == (0, 128, 0)
    words = (await hand.answer({"op": "words", "region": [10, 5, 20, 20]}))["words"]
    assert words == [{"size": (20, 20), "at": (10, 5)}]


async def test_a_program_the_user_has_open_starts_a_second_time(
    hand, mac, driver, monkeypatch, tmp_path
):
    note = tmp_path / "note.txt"
    note.write_text("x")
    said = await step(hand, "open", text=str(note))
    values = driver.did[-1][2]
    assert said["note"] == {"text": "note.txt is open"}
    assert values["creates_new_application_instance"] is True
    assert values["urls"] == [str(note.resolve())]
    assert await titles(hand) == ["note.txt"]


async def test_a_website_goes_to_the_browser_of_kohakuterrarium(hand, driver):
    site = "https://example.com"
    said = await step(hand, "open", text=site, kept=True)
    assert said["note"]["browser"] == {
        "address": site,
        "bounds": (0, 25, 1200, 800),
    }
    assert driver.did == []


async def test_what_is_not_there_is_said_with_what_is_near(hand, driver):
    missing = {"error": "APP_NOT_INSTALLED", "suggestions": ["Pixelmator"]}
    driver.says["launch_app"] = [Answer(False, True, "x", missing)]
    with pytest.raises(HandError, match="no app.*Pixelmator"):
        await step(hand, "open", text="Pixelmatr")


@pytest.mark.parametrize(
    "text, arguments, address",
    [
        ("https://a.org", "", "https://a.org"),
        ("Safari", "", ""),
        ("safari", "a.org", "https://a.org"),
        ("Safari", "https://a.org", "https://a.org"),
        ("Safari", "--private", None),
        ("TextEdit", "", None),
        ("mailto:me@a.org", "", None),
    ],
)
def test_only_what_a_browser_shows_goes_to_one(tmp_path, text, arguments, address):
    for name in ("Safari", "TextEdit"):
        (tmp_path / f"{name}.app").mkdir(exist_ok=True)
    app = str(tmp_path / "TextEdit.app")
    found = finding.find(text, arguments, tmp_path, lambda _: app, [str(tmp_path)])
    assert finding.address_of(found) == address
