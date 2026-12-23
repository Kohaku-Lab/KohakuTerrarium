"""Make the picture of an emoji or a sticker small enough to be read along a text."""

import io
from dataclasses import dataclass

from PIL import Image

MOMENTS = 4
SMALLEST, LARGEST = 96, 192
MOST_PIXELS = 16_000_000
# Behind transparent parts; light and dark lines both stand out on it.
BEHIND = (128, 132, 142)
KINDS = {"PNG": "png", "GIF": "gif", "WEBP": "webp", "JPEG": "jpg"}


@dataclass(frozen=True)
class Small:
    """``view`` is a PNG for a model; ``ending`` the kind of file the original is."""

    view: bytes
    ending: str


def make_small(content: bytes) -> Small:
    """One frame, or some moments of a moving picture side by side (requires blocking).

    Raises OSError or ValueError for what is no picture that can be shown.
    """
    with Image.open(io.BytesIO(content), formats=list(KINDS)) as image:
        if image.width * image.height > MOST_PIXELS:
            raise ValueError("The picture is too large")
        ending = KINDS[image.format or "PNG"]
        count = getattr(image, "n_frames", 1)
        chosen = sorted({count * i // MOMENTS for i in range(MOMENTS)})
        frames = []
        for number in chosen:
            image.seek(number)
            frames.append(_on_ground(image))
    width, height = frames[0].size
    strip = Image.new("RGB", (width * len(frames), height), BEHIND)
    for i, frame in enumerate(frames):
        strip.paste(frame, (i * width, 0))
    out = io.BytesIO()
    strip.save(out, "PNG", optimize=True)
    return Small(out.getvalue(), ending)


def _on_ground(image: Image.Image) -> Image.Image:
    frame = image.convert("RGBA")
    longest = max(frame.size)
    scale = min(max(longest, SMALLEST), LARGEST) / longest
    size = tuple(max(1, round(side * scale)) for side in frame.size)
    frame = frame.resize(size, Image.Resampling.LANCZOS)
    ground = Image.new("RGB", frame.size, BEHIND)
    ground.paste(frame, mask=frame.getchannel("A"))
    return ground


__all__ = ["Small", "make_small"]
