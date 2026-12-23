"""Pictures keep their size in pixels, as points are read off them."""

import io
import random

from PIL import Image

from kohakuterrarium.computer.pictures import enlarged, fitted, opened, share_different


def png(image: Image.Image) -> bytes:
    out = io.BytesIO()
    image.save(out, "PNG")
    return out.getvalue()


def test_a_heavy_picture_becomes_smaller_in_bytes_only():
    noise = Image.frombytes("RGB", (300, 200), random.Random(1).randbytes(180_000))
    heavy = png(noise)
    data, mime = fitted(heavy, 60_000)
    assert len(heavy) > 60_000 >= len(data)
    assert (mime, opened(data).size) == ("image/jpeg", (300, 200))
    assert fitted(heavy, len(heavy)) == (heavy, "image/png")


def test_a_small_region_is_doubled_and_a_large_one_left():
    small, large = png(Image.new("RGB", (60, 40))), png(Image.new("RGB", (700, 40)))
    assert opened(enlarged(small, 1280)).size == (120, 80)
    assert enlarged(large, 1280) == large


def test_the_share_counts_pixels_in_any_channel():
    before, after = Image.new("RGB", (10, 10)), Image.new("RGB", (10, 10))
    after.paste((0, 0, 200), (0, 0, 5, 10))
    after.paste((9, 9, 9), (5, 0, 10, 10))
    assert share_different(before, after) == 0.5
    assert share_different(before, Image.new("RGB", (9, 10))) == 1.0
