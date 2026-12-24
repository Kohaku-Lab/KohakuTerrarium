"""Pictures of a page through a screencast that leaves out what comes too fast."""

import asyncio
import base64

import pytest

from kohakuterrarium.browser.live.playwright import PageCast

ACK = "Page.screencastFrameAck"


class Chromium:
    """Its screencast: a change drawn while two pictures are open is never sent."""

    def __init__(self) -> None:
        self.drawn = 0
        self.open = 0
        self.on = False
        self.slow_ack = asyncio.Event()
        self.slow_ack.set()

    def on_frame(self, name, take) -> None:
        self.take = take

    def draw(self) -> None:
        self.drawn += 1
        self.emit()

    def emit(self) -> None:
        if self.on and self.open < 2:
            self.open += 1
            data = base64.b64encode(str(self.drawn).encode()).decode()
            self.take({"sessionId": 1, "data": data})

    async def send(self, method, how=None) -> None:
        await asyncio.sleep(0)
        match method:
            case "Page.startScreencast":
                self.on, self.open = True, 0
                self.emit()
            case "Page.stopScreencast":
                self.on = False
            case _ if method == ACK:
                await self.slow_ack.wait()
                self.open -= 1

    async def detach(self) -> None:
        self.on = False


@pytest.fixture
async def page():
    page = Chromium()
    page_on = type("Cdp", (), {"on": page.on_frame, "send": page.send})()
    page.cast = PageCast(page_on, lambda call: call())
    assert await page.cast.start(None, 85) == b"0"
    return page


@pytest.mark.parametrize("while_acknowledged", [0, 1, 2, 5])
@pytest.mark.parametrize("before", [1, 2, 3])
async def test_the_last_picture_is_the_page_as_it_is(page, before, while_acknowledged):
    for _ in range(before):
        page.draw()
    page.slow_ack.clear()
    seen = [asyncio.create_task(page.cast.next(0.2))]
    await asyncio.sleep(0)
    await asyncio.sleep(0)
    for _ in range(while_acknowledged):
        page.draw()
    page.slow_ack.set()
    shown = await seen[0]
    while (picture := await page.cast.next(0.2)) is not None:
        shown = picture
    assert shown == str(page.drawn).encode()


async def test_a_page_that_rests_is_not_asked_again(page):
    page.draw()
    assert await page.cast.next(0.2) == b"1"
    assert [await page.cast.next(0.06) for _ in range(3)] == [None] * 3
