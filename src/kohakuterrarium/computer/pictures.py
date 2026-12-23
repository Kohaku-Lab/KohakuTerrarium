"""Compare pictures of a screen, and fit one into the size a model request takes."""

import io

from kohakuterrarium.utils.deferred import deferred_module

Image = deferred_module("PIL.Image")
ImageChops = deferred_module("PIL.ImageChops")


# A pixel counts as different from this much in any colour channel.
DIFFERENT_BY = 24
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
