"""The live picture of a desk: when there is a new one, and what is on it."""

import asyncio
import io

import pytest
from PIL import Image

from kohakuterrarium.computer.windows.hand import view as module
from kohakuterrarium.computer.windows.hand.view import DeskView
from tests.helpers.computer.fake_windows import FakeApi, FakeDriver, FakePrint, desk_of

RED, BLUE, GREEN = (255, 0, 0), (0, 0, 255), (0, 128, 0)
GRAY = (128, 128, 128)
CLICK = {"op": "step", "step": {"do": "click"}}
SCRIPT = {"op": "step", "step": {"do": "run"}}


@pytest.fixture
def api(monkeypatch):
    monkeypatch.setattr(module, "MOVING_EVERY_S", 0.005)
    monkeypatch.setattr(module, "STILL_EVERY_S", 0.01)
    monkeypatch.setattr(module, "DRIVER_EVERY_S", 0.005)
    monkeypatch.setattr(module, "SETTLED_S", 0.02)
    monkeypatch.setattr(module, "CHECK_TOP_S", 5.0)
    monkeypatch.setattr(module, "CHECK_SOON_S", 0.01)
    monkeypatch.setattr(module, "DOUBTS_FOR_S", 0.03)
    api = FakeApi()
    api.open(1, "Paint", (150, 80, 400, 300), colour="blue")
    return api


@pytest.fixture
def view(api):
    asked, black, frozen, freed = [], set(), set(), []
    driver = FakeDriver(api)
    view = DeskView(
        desk_of(api),
        driver,
        lambda window: FakePrint(api, window, black, frozen, asked, freed),
        api,
    )
    view.asked, view.black, view.frozen, view.freed = asked, black, frozen, freed
    view.driver = driver
    return view


async def look(view, seen=-1, wait=30.0, fit=None):
    said = await view.answer(
        {"op": "view", "seen": seen, "fit": fit, "quality": 95, "wait": wait}
    )
    data = said["data"]
    return said["number"], data and Image.open(io.BytesIO(data)).convert("RGB")


def near(image, point, colour):
    return all(abs(a - b) < 12 for a, b in zip(image.getpixel(point), colour))


async def test_a_picture_comes_when_a_window_looks_different(view, api):
    first, image = await look(view)
    assert image.size == view._desk.size and near(image, (100, 100), BLUE)
    assert await look(view, first, wait=0.03) == (first, None)

    waiting = asyncio.create_task(look(view, first))
    await asyncio.sleep(0.02)
    api.there[1].colour = "red"
    second, image = await waiting
    assert second != first and near(image, (100, 100), RED)
    assert (await look(view, fit=(100, 100)))[1].size == (100, 70)


async def test_every_viewer_gets_each_change(view, api):
    (first, _), (same, _) = await asyncio.gather(look(view), look(view))
    assert first == same
    waiting = [asyncio.create_task(look(view, first)) for _ in range(2)]
    await asyncio.sleep(0.02)
    api.there[1].colour = "red"
    seen = await asyncio.gather(*waiting)
    assert all(near(image, (100, 100), RED) for _, image in seen)


async def test_a_window_that_moves_or_goes_is_a_change_too(view, api):
    first, _ = await look(view)
    api.there[1].box = (500, 400, 400, 300)
    second, image = await look(view, first)
    assert not near(image, (100, 100), BLUE) and near(image, (500, 450), BLUE)
    api.close(1)
    _, image = await look(view, second)
    assert not near(image, (500, 450), BLUE)


async def test_a_window_that_windows_draws_black_never_shows_so(view, api):
    view.black.add(1)
    first, image = await look(view)
    assert near(image, (100, 100), BLUE)
    api.there[1].colour = "red"
    _, image = await look(view, first)
    assert near(image, (100, 100), RED)


async def test_where_windows_draws_nothing_the_driver_does_and_it_is_said(api):
    def none(window):
        raise OSError("no such function")

    view = DeskView(desk_of(api), FakeDriver(api), none, api)
    first, image = await look(view)
    assert near(image, (100, 100), BLUE)
    api.there[1].colour = "red"
    second, image = await look(view, first)
    assert near(image, (100, 100), RED)
    asked = {"op": "view", "seen": second, "fit": None, "quality": 95, "wait": 0}
    said = await view.answer(asked)
    assert said["slow"] and said["data"] is None


async def test_a_window_that_stays_old_after_a_step_is_seen_through(view, api):
    first, _ = await look(view)
    view.frozen.add(1)
    with view.beside(CLICK):
        api.there[1].colour = "red"
        assert await look(view, first, wait=0.03) == (first, None)
    second, image = await look(view, first)
    assert near(image, (100, 100), RED)
    # Windows draws it right again, and is taken for it
    view.frozen.clear()
    asked = 0
    async with asyncio.timeout(30):
        while asked != view.driver.pictures:
            asked = view.driver.pictures
            second, _ = await look(view, second, wait=0.1)


async def test_a_covered_window_that_only_the_driver_has_drawn_anew_keeps_moving(
    api, monkeypatch
):
    monkeypatch.setattr(module, "DOUBTS_FOR_S", 60.0)
    woken = set()

    class Waking(FakeDriver):
        async def picture(self, process, window):
            woken.add(window)
            return await super().picture(process, window)

    view = DeskView(
        desk_of(api),
        Waking(api),
        lambda window: FakePrint(api, window, set(), {1}, [], [], woken),
        api,
    )
    seen, _ = await look(view)
    # Windows draws it once more after the driver looked: that is over now.
    woken.clear()
    with view.beside(CLICK):
        api.there[1].colour = "gray"
    seen, image = await look(view, seen)
    assert near(image, (100, 100), GRAY)
    for name, colour in (("red", RED), ("green", GREEN), ("blue", BLUE)) * 3:
        api.there[1].colour = name
        seen, image = await look(view, seen)
        assert near(image, (100, 100), colour)


async def test_the_driver_is_free_during_a_step_but_helps_beside_a_script(view, api):
    view.black.add(1)
    first, _ = await look(view)
    with view.beside(CLICK):
        asked = view.driver.pictures
        api.there[1].colour = "green"
        assert await look(view, first, wait=0.03) == (first, None)
        assert view.driver.pictures == asked
    with view.beside(SCRIPT):
        _, image = await look(view, first)
        assert near(image, (100, 100), GREEN)


async def test_a_program_that_does_not_answer_holds_no_picture_up(view, api):
    api.open(2, "Slow", (600, 80, 200, 200), colour="red")
    view.driver.silent.add(2)
    first, image = await look(view)
    assert near(image, (100, 100), BLUE)
    api.there[1].colour = "green"
    _, image = await look(view, first)
    assert near(image, (100, 100), GREEN)


async def test_nobody_watching_means_no_looks_and_no_kept_pictures(
    view, api, monkeypatch
):
    monkeypatch.setattr(module, "REST_AFTER_S", 0.02)
    first, _ = await look(view)
    await asyncio.sleep(0.05)
    looks = len(view.asked)
    await asyncio.sleep(0.05)
    assert len(view.asked) == looks
    assert view.freed == [1]
    # what comes next is drawn anew, and the viewer hears of it
    number, image = await look(view, first)
    assert number != first and near(image, (100, 100), BLUE)
