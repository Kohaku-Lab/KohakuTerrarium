"""Files a user could choose for a look of their own."""

import io
import zipfile
from collections.abc import Mapping
from pathlib import Path

import pytest
from PIL import Image, ImageDraw

#: The example that the page offers to download.
EXAMPLE = (
    Path(__file__).parents[3]
    / "src/kohakuterrarium-frontend/src/features/looks/own/example/kt-look-example.zip"
)


def drawing(
    kind: str = "PNG",
    frames: int = 1,
    canvas: tuple[int, int] = (100, 100),
    box: tuple[int, int, int, int] = (30, 40, 70, 90),
    ms: int = 100,
) -> bytes:
    """A block at ``box`` on a transparent canvas, in another colour in each frame."""
    pictures = []
    for at in range(frames):
        picture = Image.new("RGBA", canvas)
        colour = (200, 40 + at % 200, 90, 255)
        ImageDraw.Draw(picture).rectangle(
            (box[0], box[1], box[2] - 1, box[3] - 1), colour
        )
        pictures.append(picture)
    out = io.BytesIO()
    more = {}
    if frames > 1:
        more = {"save_all": True, "append_images": pictures[1:], "duration": ms}
        more |= {"lossless": True} if kind == "WEBP" else {"disposal": 2}
    pictures[0].save(out, kind, **more)
    return out.getvalue()


def without_webp(monkeypatch: pytest.MonkeyPatch) -> None:
    """Pillow as Android has it: it neither writes WebP nor knows a file of it."""
    Image.init()
    monkeypatch.delitem(Image.SAVE, "WEBP")
    monkeypatch.setitem(Image.OPEN, "WEBP", (None, lambda _: "no WebP here"))


def package(files: Mapping[str, bytes], method: int = zipfile.ZIP_DEFLATED) -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", method) as writer:
        for name, content in files.items():
            writer.writestr(name, content)
    return out.getvalue()
