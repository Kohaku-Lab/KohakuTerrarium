"""Unit tests for :mod:`kohakuterrarium.terminal.ktui.frame.look` and the figures on it."""

import asyncio
import io

import pytest
from kohakutui import App
from kohakutui.ui import Text
from PIL import Image as PILImage

from kohakuterrarium.terminal.ktui.around.looks import figure
from kohakuterrarium.terminal.ktui.frame.look import (
    CHOICES,
    FRAME,
    frame_colour,
    paint,
)

GROUND = "#f3eee7"


async def _behind(app: App, words: str) -> str | None:
    """The background the engine paints under ``words``."""
    for _ in range(3000):
        await asyncio.sleep(0.01)
        for row in app.screen_cells():
            for text, _, under, _ in row:
                if words in text:
                    return under
    raise AssertionError(f"{words} not on the screen")


@pytest.mark.parametrize("theme", CHOICES)
async def test_a_figure_gets_the_background_the_engine_paints_there(theme, monkeypatch):
    """A figure of another shade than its column stands in a square."""
    monkeypatch.setenv("COLORTERM", "truecolor")
    monkeypatch.delenv("NO_COLOR", raising=False)
    app = App(backend="test", size=(60, 10), mode="fullscreen")
    with app:
        paint(app, theme)
        app.live.add(Text("beside", background=FRAME))
        painted = await _behind(app, "beside")
        paint(app, "kohaku-dark")
        assert painted == frame_colour(app, theme)


def _packed() -> bytes:
    """A red figure, with a green pixel nobody sees at its edge."""
    img = PILImage.new("RGBA", (6, 6), (0, 0, 0, 0))
    img.paste((200, 40, 40, 255), (3, 0, 6, 6))
    img.putpixel((2, 3), (0, 255, 0, 2))
    out = io.BytesIO()
    img.save(out, "PNG")
    return out.getvalue()


def _pixels(ground: str | None) -> PILImage.Image:
    return PILImage.open(io.BytesIO(figure(_packed(), 6, ground).png)).convert("RGBA")


def test_a_figure_stands_on_its_ground_without_a_square():
    shown = _pixels(GROUND)
    assert shown.getpixel((0, 0)) == (0xF3, 0xEE, 0xE7, 255)
    assert shown.getpixel((4, 3)) == (200, 40, 40, 255)


def test_without_a_ground_what_a_terminal_mixes_in_at_the_edge_is_the_figures_colour():
    shown = _pixels(None)
    r, g, b, alpha = shown.getpixel((2, 3))
    assert alpha == 2 and r > 190 and g < 50
    assert shown.getpixel((0, 0))[3] == 0


def test_a_real_picture_is_as_big_as_the_cells_it_takes():
    """What does not fill them leaves strips of the terminal's background beside it."""
    png = figure(_packed(), 5, GROUND, cell=(9, 20)).png
    shown = PILImage.open(io.BytesIO(png)).convert("RGB")
    assert shown.size == (45, 40)
    corners = {shown.getpixel(at) for at in ((0, 0), (0, 39), (44, 0))}
    assert (0xF3, 0xEE, 0xE7) in corners and (0, 0, 0) not in corners


def test_a_file_that_is_no_picture_shows_nothing():
    assert figure(b"not a picture", 6).png is None
