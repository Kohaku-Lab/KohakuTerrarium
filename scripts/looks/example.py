"""Builds the example of a look that the page offers to download: example.py [NAME]

It is one of KT's own looks as the files a user would draw: every picture on the same
canvas with a transparent ground, named as a package needs it. The loops are APNG, which
KT reads on a phone too.
"""

import argparse
import io
import json
import zipfile
from pathlib import Path

from PIL import Image

FEATURE = Path(__file__).parents[2] / "src/kohakuterrarium-frontend/src/features/looks"
GIRLS = FEATURE / "pictures/girls"
TARGET = FEATURE / "own/example/kt-look-example.zip"
# Px for the side of the still picture, and the canvas around the largest loop.
UNIT = 180
CANVAS = (270, 254)
LOOPS = {"work": "working", "wait": "waiting", "idle": "idle", "sleep": "sleeping"}
# So that two packages of the same pictures are the same file.
DATE = (2026, 1, 1, 0, 0, 0)


def on_canvas(picture: Image.Image, width: float, height: float) -> Image.Image:
    size = (round(width * UNIT), round(height * UNIT))
    canvas = Image.new("RGBA", CANVAS)
    left, top = (CANVAS[0] - size[0]) // 2, CANVAS[1] - size[1]
    canvas.paste(picture.resize(size, Image.LANCZOS), (left, top))
    return canvas


def moving(frames: list[Image.Image], ms: list[int]) -> bytes:
    """The frames as an APNG of 256 colours, which they share."""
    wide, high = CANVAS
    strip = Image.new("RGBA", (wide, high * len(frames)))
    for at, frame in enumerate(frames):
        strip.paste(frame, (0, high * at))
    strip = strip.quantize(method=Image.FASTOCTREE, dither=Image.Dither.NONE)
    first, *more = [
        strip.crop((0, high * at, wide, high * (at + 1))) for at in range(len(frames))
    ]
    clip = io.BytesIO()
    how = {"duration": ms, "loop": 0, "optimize": True}
    first.save(clip, "PNG", save_all=True, append_images=more, **how)
    return clip.getvalue()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("name", nargs="?", default="kt")
    name = parser.parse_args().name
    loops = json.loads((GIRLS / "loops.json").read_text("utf-8"))[name]
    files = {}
    still = io.BytesIO()
    lean = Image.open(GIRLS / name / "still.webp").convert("RGBA")
    on_canvas(lean, 1, 1).save(still, "PNG", optimize=True)
    files["still.png"] = still.getvalue()
    for loop, said in loops.items():
        if loop not in LOOPS:
            continue
        sheet = Image.open(GIRLS / name / f"{loop}.webp").convert("RGBA")
        columns, count = said["columns"], len(said["ms"])
        wide, high = sheet.width // columns, sheet.height // -(-count // columns)
        frames = []
        for at in range(count):
            left, top = at % columns * wide, at // columns * high
            frame = sheet.crop((left, top, left + wide, top + high))
            frames.append(on_canvas(frame, said["width"], said["height"]))
        files[f"{LOOPS[loop]}.png"] = moving(frames, said["ms"])
    TARGET.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(TARGET, "w") as package:
        for file, content in files.items():
            package.writestr(zipfile.ZipInfo(file, DATE), content)
            print(file, len(content) // 1024, "KB")
    print(TARGET.name, TARGET.stat().st_size // 1024, "KB")


if __name__ == "__main__":
    main()
