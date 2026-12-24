"""Compare pictures of a screen, and fit one into the size a model request takes."""

import io

from kohakuterrarium.utils.deferred import deferred_module

Image = deferred_module("PIL.Image")
ImageChops = deferred_module("PIL.ImageChops")


# A pixel counts as different from this much in any colour channel.
DIFFERENT_BY = 24
# The same where a picture is not shown again because of it.
SHOWN_AGAIN_BY = 6
# What is left around a part that changed, so that one sees where it belongs.
AROUND_PART = 16
JPEG_QUALITIES = (90, 80, 70, 60, 45, 30)


def opened(data: bytes) -> "Image.Image":
    return Image.open(io.BytesIO(data)).convert("RGB")


def share_different(a: "Image.Image", b: "Image.Image") -> float:
    """The part of the pixels that differ, 0 to 1; pictures of two sizes differ wholly."""
    if a.size != b.size:
        return 1.0
    red, green, blue = ImageChops.difference(a, b).split()
    strongest = ImageChops.lighter(ImageChops.lighter(red, green), blue)
    counts = strongest.histogram()
    return sum(counts[DIFFERENT_BY + 1 :]) / (a.width * a.height)


def part_different(before: bytes, now: bytes) -> tuple[int, int, int, int] | None:
    """The part of ``now`` that holds all that differs, with a little around it.

    Its width is 0 when nothing does. ``None`` for pictures of two sizes.
    """
    a, b = opened(before), opened(now)
    if a.size != b.size:
        return None
    red, green, blue = ImageChops.difference(a, b).split()
    strongest = ImageChops.lighter(ImageChops.lighter(red, green), blue)
    box = strongest.point(lambda value: 255 * (value > SHOWN_AGAIN_BY)).getbbox()
    if box is None:
        return 0, 0, 0, 0
    left, top = max(0, box[0] - AROUND_PART), max(0, box[1] - AROUND_PART)
    right = min(b.width, box[2] + AROUND_PART)
    bottom = min(b.height, box[3] + AROUND_PART)
    return left, top, right - left, bottom - top


def cut_out(png: bytes, region: tuple[int, int, int, int]) -> bytes:
    """The part ``region`` of a picture, as a PNG."""
    x, y, width, height = region
    out = io.BytesIO()
    opened(png).crop((x, y, x + width, y + height)).save(out, "PNG")
    return out.getvalue()


def fitted(png: bytes, max_bytes: int) -> tuple[bytes, str]:
    """``png`` or a JPEG of the same width and height, with its media type.

    Points a model reads off the picture are points of the screen, so its size
    in pixels never changes.
    """
    if len(png) <= max_bytes:
        return png, "image/png"
    image = opened(png)
    data = b""
    for quality in JPEG_QUALITIES:
        out = io.BytesIO()
        image.save(out, "JPEG", quality=quality, optimize=True)
        data = out.getvalue()
        if len(data) <= max_bytes:
            break
    return data, "image/jpeg"


def enlarged(png: bytes, up_to: int) -> bytes:
    """A small picture at twice its size, when that stays within ``up_to`` pixels a side."""
    image = opened(png)
    if max(image.size) * 2 > up_to:
        return png
    out = io.BytesIO()
    image.resize((image.width * 2, image.height * 2), Image.Resampling.LANCZOS).save(
        out, "PNG"
    )
    return out.getvalue()
