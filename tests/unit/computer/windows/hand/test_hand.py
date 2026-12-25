"""Steps in windows behind the user's own, and what is told of them."""

import asyncio
import io
import threading

import pytest
from PIL import Image

from kohakuterrarium.screen import effect
from kohakuterrarium.computer.windows.hand import hand as module
from kohakuterrarium.computer.windows.hand.desk.arrivals import Arrivals
from kohakuterrarium.computer.windows.hand.entrance.pipe import EntranceSlowError
from kohakuterrarium.computer.windows.hand.hand import (
    Hand,
    HandError,
    UserWorksError,
)
from kohakuterrarium.computer.windows.hand.menus import Entry, Menus
from kohakuterrarium.computer.windows.hand.opening.opener import Opener
from kohakuterrarium.computer.windows.hand.desk.user import FrontGuard, UserWatch
from tests.helpers.computer.fake_windows import (
    LOST,
    REFUSED,
    USERS,
    FakeApi,
    FakeDriver,
    FakeEntrances,
    FakeMenuCalls,
    FakePage,
    FakeScrolling,
    FakeWindow,
    desk_of,
    own_ways,
)


@pytest.fixture
def api(monkeypatch):
    monkeypatch.setattr(module, "CLEAR_WITHIN_S", 0.05)
    monkeypatch.setattr(module, "SCROLLED_WITHIN_S", 0.03)
    monkeypatch.setattr(module, "ASK_EVERY_S", 0.01)
    monkeypatch.setattr(module, "LISTENS_WITHIN_S", 0.05)
    for name in ("TYPED_S", "PRESSED_S", "LOOK_EVERY_S"):
        monkeypatch.setattr(effect, name, 0.01)
    api = FakeApi()
    api.open(1, "Bank", (100, 50, 900, 700), USERS, "red")
    api.open(2, "Paint", (150, 80, 400, 300), colour="blue")
    return api


@pytest.fixture
def driver(api):
    return FakeDriver(api)


@pytest.fixture
def hand(api, driver):
    ran = []

    def script(*args):
        ran.append(args)
        return {"exit": 0, "text": "", "cut": False}

    user = UserWatch(api)
    arrivals = Arrivals(api)
    desk = desk_of(api, arrivals)
    calls, scrolling = FakeMenuCalls(), FakeScrolling(api)
    entrances = FakeEntrances(api)
    quiet = {"menus": Menus(calls), "scrolling": scrolling, "entrances": entrances}
    own = own_ways(api)
    quiet |= own
    quiet["opener"] = Opener(desk, arrivals, entrances, threading.Event())
    hand = Hand(desk, user, driver, script, threading.Event(), arrivals, **quiet)
    hand.user, hand.calls, hand.scrolling = user, calls, scrolling
    hand.desk, hand.own = desk, own
    hand.entrances = entrances
    hand.ran = ran
    return hand


async def step(hand, **values):
    return (await hand.answer({"op": "step", "step": values}))["note"]


async def picture(hand, region=None) -> Image.Image:
    said = await hand.answer({"op": "picture", "region": region})
    return Image.open(io.BytesIO(said["data"])).convert("RGB")


async def test_the_picture_has_the_creatures_windows_and_no_others(hand):
    image = await picture(hand)
    assert image.size == (1000, 700)
    assert image.getpixel((60, 40)) == (0, 0, 255)
    colours = {colour for _, colour in image.getcolors()}
    assert colours == {(0, 0, 255), module.BACKGROUND}
    part = await picture(hand, [40, 20, 20, 20])
    assert part.size == (20, 20) and part.getpixel((19, 19)) == (0, 0, 255)


async def test_words_are_read_in_the_creatures_windows_where_they_stand(api, driver):
    def read(image, left, top):
        """One word that fills what is blue."""
        x, y, right, bottom = (
            image.convert("RGB")
            .getchannel("B")
            .point(lambda value: 255 * (value > 200))
            .getbbox()
        )
        return [{"x": left + x, "y": top + y, "size": (right - x, bottom - y)}]

    arrivals = Arrivals(api)
    desk, user = desk_of(api, arrivals), UserWatch(api)
    quiet = {"menus": Menus(FakeMenuCalls()), "scrolling": FakeScrolling(api)}
    quiet |= {"entrances": FakeEntrances(api), "opener": None, **own_ways(api)}
    hand = Hand(desk, user, driver, None, threading.Event(), arrivals, read, **quiet)
    whole = await hand.answer({"op": "words", "region": None})
    assert whole["words"] == [{"x": 50, "y": 30, "size": (400, 300)}]
    part = await hand.answer({"op": "words", "region": [40, 20, 30, 40]})
    assert part["words"] == [{"x": 50, "y": 30, "size": (20, 30)}]


async def test_a_place_without_a_reader_says_so(hand):
    with pytest.raises(HandError, match="look at the picture"):
        await hand.answer({"op": "words", "region": None})


async def test_points_are_counted_in_the_window_that_is_hit(hand, api, driver):
    api.open(3, "Notes", (200, 100, 100, 100))
    await step(hand, do="click", x=120, y=70, button="right", count=2)
    await step(hand, do="click", x=60, y=40)
    # the first window is on top now, also where the other one was
    await step(hand, do="click", x=120, y=70)
    assert [(tool, window) for tool, window, _ in driver.told] == [
        *(("click", 3), ("click", 2), ("click", 2)),
    ]
    first, second = driver.told[0][2], driver.told[1][2]
    assert first == {"x": 20, "y": 20, "button": "right", "count": 2}
    assert (second["x"], second["y"]) == (10, 10)
    with pytest.raises(HandError, match="no window at"):
        await step(hand, do="click", x=900, y=600)


async def test_a_lost_click_that_opened_a_dialog_counts_as_done(hand, api, driver):
    driver.says["click"] = LOST

    def save():
        api.there[2].enabled = False
        api.open(3, "Save as", (200, 100, 200, 100), owner=2)

    driver.on["click"] = save
    await step(hand, do="click", x=60, y=40)
    listed = (await hand.answer({"op": "windows"}))["windows"]
    assert [(w["title"], w["active"]) for w in listed] == [
        *(("Paint", False), ("Save as", True)),
    ]
    # the keys go to the dialog, as the window below does not listen
    await step(hand, do="key", keys="Enter")
    assert hand.own["keyboard"].told == [(3, [], "return")]


async def test_a_lost_click_counts_as_done_when_the_window_changed(hand, api, driver):
    await picture(hand)
    driver.says["click"] = LOST
    driver.on["click"] = lambda: setattr(api.there[2], "colour", "green")
    await step(hand, do="click", x=60, y=40)


async def test_a_lost_click_with_nothing_to_see_is_told_as_it_is(hand, api, driver):
    await picture(hand)
    driver.says["click"] = LOST
    with pytest.raises(HandError, match="look before you do it again"):
        await step(hand, do="click", x=60, y=40)
    # a change from before the click proves nothing
    api.there[2].colour = "green"
    with pytest.raises(HandError, match="look before you do it again"):
        await step(hand, do="click", x=60, y=40)


async def test_a_button_of_a_dialog_behind_is_pressed_by_the_dialog(hand, api, driver):
    """The driver says "sent" for a click such a dialog ignores."""

    def ask():
        api.open(3, "Delete?", (200, 100, 200, 100), button=(300, 160, 60, 20))

    ask()
    # beside the button, and what is no plain click, is left to the driver
    await step(hand, do="click", x=110, y=60)
    await step(hand, do="click", x=210, y=115, button="right")
    assert [told[1] for told in driver.told] == [3, 3] and 3 in api.there
    said = await hand.answer(
        {"op": "step", "step": {"do": "click", "x": 210, "y": 115}}
    )
    assert said["window"]["title"] == "Delete?"
    assert 3 not in api.there and len(driver.told) == 2
    ask()
    api.front_window, api.idle = 3, 5
    hand.user.look()
    with pytest.raises(UserWorksError):
        await step(hand, do="click", x=210, y=115)
    assert 3 in api.there


@pytest.mark.parametrize(
    ("tool", "wanted", "words"),
    [
        ("press_key", {"do": "key", "keys": "ctrl+s"}, "click where"),
        ("press_key", {"do": "key", "keys": "win+r"}, "Windows key"),
        ("type_text", {"do": "type", "text": "a"}, "click where"),
        ("scroll", {"do": "scroll", "dy": 3}, "wheel"),
        ("click", {"do": "click", "x": 60, "y": 40, "with": "ctrl"}, "background"),
    ],
)
async def test_what_does_not_work_says_so_and_what_else_to_do(
    hand, api, driver, tool, wanted, words
):
    driver.says[tool] = REFUSED
    hand.own["keyboard"].deaf.add(2)
    # a window that opens meanwhile does not make it done
    driver.on[tool] = lambda: api.open(9, "Hint", (200, 100, 50, 50))
    with pytest.raises(HandError, match=words):
        await step(hand, **wanted)


async def test_text_goes_where_it_went_before_the_window_gave_the_front_back(
    hand, api, driver
):
    where = []
    driver.on["type_text"] = lambda: where.append(api.listens(2))
    hand.own["keyboard"].deaf.add(2)
    guard = FrontGuard(api, hand.desk)
    guard.look()
    await step(hand, do="click", x=60, y=40)
    # the click chose another part, and the program came to the front with it
    api.parts[2], api.may_set_front = 21, 0
    api.raise_front(2)
    guard.look()
    assert api.front_window == 1 and not api.listens(2)
    await step(hand, do="type", text="a")
    assert where == [21]
    api.parts.clear()
    api.gone_parts.add(21)
    with pytest.raises(HandError, match="click"):
        await step(hand, do="type", text="b")
    assert where == [21]


async def test_a_window_of_the_user_that_steps_back_is_still_worked_in(hand, api):
    assert (await hand.answer({"op": "show", "title": "Bank"}))["found"]
    api.open(3, "Mail", (0, 0, 90, 70), USERS)
    api.front_window, api.may_set_front = 3, 0
    guard = FrontGuard(api, hand.desk)
    await step(hand, do="click", x=60, y=40)
    api.raise_front(1)
    guard.look()
    assert api.front_window == 3 and api.is_minimised(1)
    lay = {window.id: window for window in hand.desk.windows()}[1]
    assert (lay.width, lay.height) == (900, 700) and not hand.desk.is_whole()

    waiting = asyncio.create_task(step(hand, do="key", keys="b"))
    await asyncio.sleep(0.03)
    assert not waiting.done()
    guard.look()
    await waiting
    assert hand.own["keyboard"].told == [(1, [], "b")]


async def test_a_click_that_takes_the_pointer_gives_it_back_with_the_front(
    hand, api, driver
):
    borrowed = hand.own["pointer"].is_borrowed
    user = UserWatch(api, is_borrowed=borrowed)
    guard = FrontGuard(api, hand.desk, is_borrowed=borrowed)
    api.front_window, api.pointer_at, api.idle = 1, (700, 500), 5000

    def with_the_pointer():
        api.pointer_at, api.button, api.idle = (160, 90), True, 0
        api.raise_front(2)
        for look in (user.look, guard.look):
            look()
        api.button = False

    driver.on["click"] = with_the_pointer
    await step(hand, do="click", x=60, y=40)
    user.look()
    assert api.pointer_at == (700, 500) and api.front_window == 1
    assert not user.works_in(2)

    def and_the_user_moves_on():
        with_the_pointer()
        api.pointer_at = (300, 300)

    driver.on["click"] = and_the_user_moves_on
    await step(hand, do="click", x=60, y=40)
    assert api.pointer_at == (300, 300)


async def test_what_a_program_of_tk_does_not_hear_is_told(hand, api, driver):
    api.there[2].kind = "TkTopLevel"
    api.there[21] = FakeWindow("press", (160, 90, 80, 20), kind="Button", part_of=2)
    with pytest.raises(HandError, match="not clicked"):
        await step(hand, do="click", x=70, y=45)
    with pytest.raises(HandError, match="not dragged"):
        await step(hand, do="drag", path=[[70, 150], [170, 150]])
    assert driver.told == []
    await step(hand, do="click", x=70, y=150)
    assert [tool for tool, *_ in driver.told] == ["click"]


async def test_a_shortcut_of_a_menu_goes_through_the_menu(hand, api, driver):
    hand.calls.bars[2] = (Entry("File", opens=(Entry("Save", "Ctrl+S", 7),)),)
    await step(hand, do="key", keys="ctrl+s")
    assert hand.calls.sent == [(2, 7)] and hand.own["keyboard"].told == []
    await step(hand, do="key", keys="ctrl+shift+s")
    assert hand.own["keyboard"].told == [(2, ["ctrl", "shift"], "s")]


async def test_text_and_keys_without_an_effect_are_told_and_stop_nothing(hand, driver):
    async def said(**values):
        return (await hand.answer({"op": "step", "step": values}))["note"]

    assert await said(do="type", text="a") is None
    hand.own["keyboard"].losing.add(2)
    assert await said(do="type", text="b")
    assert await said(do="type", text=" ") is None
    assert "ctrl+v" in (await said(do="key", keys="ctrl+v"))["text"]
    # copying shows nothing in any program
    assert await said(do="key", keys="ctrl+c") is None
    told = [told[1] for told in hand.own["keyboard"].told]
    assert told == ["a", "b", " ", ["ctrl"], ["ctrl"]]
    # it calls keys sent that a program never got
    assert driver.told == []


async def test_a_window_that_gets_no_keys_from_kt_gets_them_from_the_driver(
    hand, driver
):
    hand.own["keyboard"].deaf.add(2)
    await step(hand, do="key", keys="ctrl+shift+Esc")
    await step(hand, do="type", text="琥珀\r\n", ms=8.4)
    assert driver.told == [
        ("press_key", 2, {"key": "escape", "modifiers": ["ctrl", "shift"]}),
        ("type_text", 2, {"text": "琥珀\n", "literal": True, "delay_ms": 8}),
    ]


async def test_keys_wait_while_the_user_types_in_the_same_program(hand, api, driver):
    hand.own["keyboard"].one_program = True
    # they only move the mouse there
    api.front_window, api.idle, api.pointer_at = 1, 6, (4, 4)
    hand.user.look()
    await step(hand, do="key", keys="ctrl+a")
    assert len(hand.own["keyboard"].told) == 1
    hand.own["keyboard"].told.clear()
    api.idle, api.button = 5, True
    hand.user.look()
    for values in ({"do": "key", "keys": "ctrl+a"}, {"do": "type", "text": "a"}):
        with pytest.raises(UserWorksError) as fault:
            await step(hand, **values)
        assert fault.value.title == "Bank"
    assert driver.told == hand.own["keyboard"].told == []


async def test_a_menu_the_driver_leaves_out_is_shown_and_clicked(hand, api, driver):
    api.open(6, "", (150, 100, 100, 200), colour="yellow")
    driver.silent.add(6)
    assert (await picture(hand)).getpixel((60, 60)) == (255, 255, 0)
    await step(hand, do="click", x=60, y=60)
    assert hand.own["mouse"].told == [("click", 6, (160, 110), "left", 1)]
    assert driver.told == []


async def test_clicks_and_drags_the_driver_refuses_are_told_to_the_window(hand, driver):
    driver.says |= {"click": REFUSED, "drag": REFUSED}
    await step(hand, do="click", x=60, y=40, button="right")
    await step(hand, do="drag", path=[[60, 40], [90, 80]], ms=320)
    assert hand.own["mouse"].told == [
        ("click", 2, (160, 90), "right", 1),
        ("drag", 2, (160, 90), (190, 130), "left", 320, 20),
    ]


async def test_a_menu_step_chooses_in_the_window_on_top_unless_the_user_is_in_it(
    hand, api
):
    hand.calls.bars[2] = (Entry("File", opens=(Entry("Save", "", 7),)),)
    await step(hand, do="menu", text="File > Save")
    assert hand.calls.sent == [(2, 7)]
    with pytest.raises(HandError, match="Save"):
        await step(hand, do="menu", text="File > Print")
    api.front_window, api.idle = 2, 5
    hand.user.look()
    with pytest.raises(UserWorksError):
        await step(hand, do="menu", text="File > Save")
    assert hand.calls.sent == [(2, 7)]


@pytest.mark.parametrize("way", [0, 2])
async def test_what_the_wheel_does_not_reach_scrolls_another_way(
    hand, api, driver, way
):
    driver.says["scroll"] = REFUSED
    hand.scrolling.known[2] = way
    await step(hand, do="scroll", dy=3, x=60, y=40)
    # the window lies at (150, 80) on the monitor and at (50, 30) on the desk
    assert hand.scrolling.at == [(160, 90, 0, 3)]


async def test_a_page_goes_to_its_place_before_other_ways_are_tried(hand, driver):
    driver.says["scroll"] = REFUSED
    hand.scrolling.known[2] = 0
    hand.own["pages"].moved[2] = []
    await step(hand, do="scroll", dy=3, x=60, y=40)
    assert hand.own["pages"].moved[2] == [(160, 90, 0, 3)]
    assert hand.scrolling.at == []


async def test_keys_text_and_wheel_reach_the_window_on_top(hand, driver):
    await step(hand, do="key", keys="ctrl+shift+Esc", count=2)
    await step(hand, do="type", text="琥珀\r\n", ms=8.4)
    await step(hand, do="scroll", dy=-2, x=60, y=40)
    combo = (2, ["ctrl", "shift"], "escape")
    assert hand.own["keyboard"].told == [combo, combo, (2, "琥珀\n")]
    wheel = {"x": 10, "y": 10, "direction": "up", "amount": 2}
    assert driver.told == [("scroll", 2, wheel)]


async def test_the_clicked_window_has_the_keys_and_not_its_palette(hand, api, driver):
    api.open(3, "Colours", (400, 200, 100, 100), owner=2)
    await step(hand, do="click", x=60, y=40)
    await step(hand, do="key", keys="b")
    # a window that waits for its dialog hears nothing
    api.there[2].enabled = False
    await step(hand, do="key", keys="b")
    api.there[2].enabled = True
    api.open(4, "Name", (150, 80, 100, 50), owner=2)
    await step(hand, do="key", keys="b")
    assert [window for _, window, _ in driver.told] == [2]
    assert [window for window, *_ in hand.own["keyboard"].told] == [2, 3, 4]


async def test_a_window_of_qt_is_turned_to_and_clicked_without_the_driver(
    hand, api, driver
):
    """Its programs time out when the driver asks them what lies at a point, and one
    clicked before it was turned to gives its keys to nobody."""
    api.there[2].kind, api.there[2].client = "Qt6102QWindowIcon", 20
    await step(hand, do="click", x=60, y=60, count=2)
    assert hand.own["keyboard"].told == [(2, "turned to")] and not driver.told
    assert hand.own["mouse"].told == [("click_in_qt", 2, (160, 110), "left", 2)]
    # the bar with the title is of Windows
    await step(hand, do="click", x=60, y=40)
    assert [told[0] for told in driver.told] == ["click"]
    # a menu closes when the window below it is left
    api.open(3, "", (200, 100, 100, 100), owner=2, kind="Qt6102QWindowPopupSaveBits")
    await step(hand, do="click", x=120, y=70)
    assert len(hand.own["keyboard"].told) == 1
    assert hand.own["mouse"].told[-1][:2] == ("click_in_qt", 3)


async def test_a_palette_of_qt_that_opens_does_not_get_the_text(hand, api):
    api.there[2].kind = "Qt6102QWindowIcon"
    api.let_listen(2, 2)
    await step(hand, do="click", x=60, y=60)
    api.open(3, "Paint", (400, 200, 90, 90), owner=2, kind="Qt6102QWindowToolSaveBits")
    await step(hand, do="type", text="son")
    assert hand.own["keyboard"].told[-1] == (2, "son")


async def test_a_drag_is_one_straight_stretch(hand, driver):
    await step(hand, do="drag", path=[[60, 40], [90, 80]], ms=320)
    tool, window, values = driver.told[0]
    assert (values["from_x"], values["to_y"]) == (10, 50)
    assert (values["duration_ms"], values["steps"]) == (320, 20)
    with pytest.raises(HandError, match="drag of its own"):
        await step(hand, do="drag", path=[[60, 40], [90, 80], [60, 80]])
    assert len(driver.told) == 1


async def test_what_the_user_does_in_the_panel_is_a_click_or_a_drag(hand, driver):
    await step(hand, do="down", x=60, y=40)
    await step(hand, do="move", x=61, y=41)
    await step(hand, do="up", x=61, y=41)
    await step(hand, do="down", x=60, y=40, button="right")
    await step(hand, do="up", x=100, y=90)
    assert [tool for tool, _, _ in driver.told] == ["click", "drag"]
    assert driver.told[1][2]["button"] == "right"
    await step(hand, do="down", x=60, y=40)
    await hand.answer({"op": "let_go"})
    await step(hand, do="up", x=60, y=40)
    assert len(driver.told) == 2


async def test_a_program_busy_with_its_dialog_keeps_its_last_picture(hand, driver):
    await picture(hand)
    driver.silent.add(2)
    assert (await picture(hand)).getpixel((60, 40)) == (0, 0, 255)


async def test_with_nothing_open_the_creature_learns_how_to_open(hand, api):
    api.close(2)
    for wanted in ({"do": "click", "x": 5, "y": 5}, {"do": "type", "text": "a"}):
        with pytest.raises(HandError, match="`open` step opens one"):
            await step(hand, **wanted)
    assert (await picture(hand)).getcolors() == [(700_000, module.BACKGROUND)]


async def test_a_script_runs_in_the_folder_and_lists_have_no_name(hand, api):
    assert (await step(hand, do="run", code="krita", timeout=60))["exit"] == 0
    language, code, seconds, *_ = hand.ran[0]
    assert (language, code, seconds) == ("bash", "krita", 60.0)
    api.open(4, "", (200, 100, 60, 90))
    listed = (await hand.answer({"op": "windows"}))["windows"]
    assert [window["title"] for window in listed] == ["Paint"]


async def test_a_window_of_the_user_is_used_when_it_is_shown(hand, api, driver):
    api.open(5, "Heart - Krita", (0, 0, 2000, 1000), USERS, "green")
    assert (await hand.answer({"op": "others"}))["titles"] == ["Heart - Krita", "Bank"]
    with pytest.raises(HandError):
        await step(hand, do="click", x=900, y=600)
    found = await hand.answer({"op": "show", "title": "krita"})
    assert found == {"found": {"title": "Heart - Krita", "users": True}}
    said = await hand.answer(
        {"op": "step", "step": {"do": "drag", "path": [(10, 10), (500, 250)]}}
    )
    assert said["window"] == {"title": "Heart - Krita", "users": True}
    values = driver.told[-1][2]
    assert driver.told[-1][1] == 5
    assert (values["from_x"], values["to_x"], values["to_y"]) == (20, 1000, 500)
    # the green window lies over the desk, half its size
    image = await picture(hand)
    assert image.getpixel((990, 490)) == (0, 128, 0)
    assert image.getpixel((990, 510)) == module.BACKGROUND
    assert await hand.answer({"op": "show", "title": "paint"}) == {
        "found": {"title": "Paint", "users": False}
    }
    assert (await picture(hand)).getpixel((60, 40)) == (0, 0, 255)
    assert await hand.answer({"op": "show", "title": "nothing"}) == {"found": None}


async def test_nothing_is_done_while_the_user_works_in_that_window(hand, api, driver):
    api.front_window, api.idle = 2, 5
    hand.user.look()
    for values in ({"do": "click", "x": 60, "y": 40}, {"do": "type", "text": "a"}):
        with pytest.raises(UserWorksError) as fault:
            await step(hand, **values)
        assert fault.value.title == "Paint"
    assert driver.told == []
    api.front_window, api.idle = 1, 6
    hand.user.look()
    await step(hand, do="click", x=60, y=40)
    assert len(driver.told) == 1


@pytest.fixture
def page(hand, api):
    """The page of window 2, below a title of 50 pixels."""
    api.pages[2] = (0, 50, 400, 250)
    return hand.entrances.pages.setdefault(2, FakePage())


async def test_a_program_with_an_entrance_is_driven_through_its_page(
    hand, api, driver, page
):
    await step(hand, do="click", x=150, y=180, count=2, **{"with": "ctrl"})
    await step(hand, do="type", text="a\nb")
    await step(hand, do="key", keys="ctrl+shift+s", count=2)
    await step(hand, do="scroll", x=250, y=205, dy=3)
    await step(hand, do="drag", path=[(50, 80), (250, 205)], ms=160)
    assert page.told == [
        ("click", (0.25, 0.4), "left", 2, ["ctrl"]),
        ("type", "a\nb", 0),
        *[("press", ["ctrl", "shift"], "s")] * 2,
        ("scroll", (0.5, 0.5), 0, 3),
        ("drag", (0.0, 0.0), (0.5, 0.5), "left", [], 160, 10),
    ]
    assert driver.told == []


async def test_beside_the_page_the_window_is_told_and_in_dialogs_the_driver_acts(
    hand, api, driver, page
):
    """The driver would bring a browser to the front, and lose a drag in it."""
    await step(hand, do="click", x=150, y=60)
    await step(hand, do="drag", path=[[150, 60], [200, 65]])
    api.open(3, "Save as", (200, 100, 200, 100), owner=2)
    await step(hand, do="click", x=150, y=80)
    told = [(tool, window) for tool, window, *_ in hand.own["mouse"].told]
    assert told == [("click", 2), ("drag", 2)]
    assert [(tool, window) for tool, window, _ in driver.told] == [("click", 3)]
    assert page.told == []


async def test_the_page_is_left_alone_while_the_user_works_in_it(hand, api, page):
    api.front_window = 2
    api.idle = 0
    hand.user.look()
    api.idle = -1
    hand.user.look()
    with pytest.raises(UserWorksError):
        await step(hand, do="type", text="a")
    assert page.told == []


async def test_a_page_that_does_not_answer_counts_when_a_dialog_opened(hand, api, page):
    page.fault = EntranceSlowError("no answer")
    with pytest.raises(HandError, match="may still have happened"):
        await step(hand, do="click", x=150, y=180)

    class Opens(EntranceSlowError):
        def __init__(self):
            api.open(3, "Open file", (200, 100, 200, 100), owner=2)

    async def click(*values):
        raise Opens

    page.click = click
    await step(hand, do="click", x=150, y=180)


async def test_the_words_of_a_page_take_the_place_of_those_read_from_the_picture(
    hand, api, page
):
    # the window lies at (50, 30) on the desk, its page 50 pixels lower
    page.words = [
        ("Save", 0.1, 0.1, 0.1, 0.08),
        ("all", 0.21, 0.1, 0.05, 0.08),
        ("covered", 0.8, 0.8, 0.1, 0.08),
    ]
    api.open(4, "Palette", (400, 200, 200, 200))
    row = {"width": 60, "height": 20, "parts": []}
    read = [
        {"text": "Save a11", "x": 90, "y": 105, **row},
        {"text": "a picture", "x": 90, "y": 200, **row},
    ]
    hand._read = lambda image, left, top: read
    lines = (await hand.answer({"op": "words", "region": None}))["words"]
    assert [line["text"] for line in lines] == ["Save all", "a picture"]
    assert [(p["text"], p["x"], p["y"], p["width"]) for p in lines[0]["parts"]] == [
        ("Save", 90, 105, 40),
        ("all", 134, 105, 20),
    ]


async def test_what_cannot_be_opened_says_so_and_does_nothing(hand):
    with pytest.raises(HandError, match="no program, file or address 'nowhere.txt'"):
        await step(hand, do="open", text="nowhere.txt")
