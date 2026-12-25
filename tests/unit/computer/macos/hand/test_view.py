"""The live picture of a desk on a Mac."""

import io

from PIL import Image

from kohakuterrarium.computer.macos.hand.view import DeskView
from tests.helpers.computer.fake_mac import OURS, FakeDriver, FakeMac, desk_on


async def test_each_viewer_gets_what_is_new_to_them(monkeypatch):
    mac = FakeMac()
    desk, owners, _ = desk_on(mac)
    owners.begin(process=OURS)
    mac.open(2, OURS, "Paint", (0, 25, 400, 300), colour="blue")
    driver = FakeDriver(mac)
    view = DeskView(desk, driver)

    async def look(seen, wait=0.0):
        said = await view.answer(
            {"op": "view", "seen": seen, "fit": [600, 600], "quality": 80, "wait": wait}
        )
        return said["number"], said["data"]

    number, data = await look(-1)
    image = Image.open(io.BytesIO(data))
    assert image.size == (600, 400) and image.getpixel((50, 50))[2] > 200
    assert await look(number) == (number, None)
    assert (await look(-1))[1]
    # a step wakes the one who waits
    with view.beside({"op": "step", "step": {"do": "type"}}):
        driver.texts[2] = "hello"
    changed, data = await look(number, wait=2.0)
    assert changed == number + 1 and data
