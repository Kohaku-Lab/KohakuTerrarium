"""Builds the pictures of KT's own looks from the drawings:
build.py DRAWINGS [NAME...] [--quality N]

``looks.json`` of ``kohakuterrarium.looks`` says who there is. Each of them gets her leaning picture, her
face and one sheet per loop. Beside a loop stands in ``loops.json`` how large it is drawn, in sizes of the
leaning picture, so that the head keeps its size: ``width`` and ``height`` of a frame
and ``tall``, how high the drawing in it reaches. The animals become one row of frames.
"""

import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageChops, ImageSequence
from scipy.signal import fftconvolve

ROOT = Path(__file__).parents[2]
LOOKS = ROOT / "src/kohakuterrarium/looks/looks.json"
PICTURES = ROOT / "src/kohakuterrarium-frontend/src/features/looks/pictures"
GIRLS = PICTURES / "girls"
ANIMALS = PICTURES / "animals"
LOOPS = ("work", "busy", "wait", "idle", "sleep")
COLUMNS = 4
LEAN = 480
FACE = 96
ANIMAL = 176
# The side of the pictures while heads are compared, and the sizes tried.
SMALL = 104
SIZES = np.arange(0.5, 1.13, 0.02)
# This many px of a loop are as long as the side of the leaning picture before it grows.
UNIT = 312
# No loop reaches higher than this, in sizes of the leaning picture.
TALLEST = 1.35


def write(path: Path, said: dict) -> None:
    text = json.dumps(said, ensure_ascii=False, indent=1) + "\n"
    path.write_text(text, encoding="utf-8", newline="\n")


def frames_of(path: Path) -> tuple[list[Image.Image], list[int]]:
    with Image.open(path) as clip:
        pairs = [
            (frame.convert("RGBA"), frame.info["duration"])
            for frame in ImageSequence.Iterator(clip)
        ]
    return [frame for frame, _ in pairs], [ms for _, ms in pairs]


def grey(picture: Image.Image, scale: float) -> np.ndarray:
    ground = Image.new("RGBA", picture.size, (128, 128, 128, 255))
    ground.alpha_composite(picture)
    size = (round(picture.width * scale), round(picture.height * scale))
    small = ground.convert("L").resize(size, Image.LANCZOS)
    return np.asarray(small).astype(float) - 128


def highest(frames: list[Image.Image]) -> int:
    """How far the drawing reaches up from the lower edge in any frame, in px."""
    whole = frames[0].getchannel("A")
    for frame in frames:
        whole = ImageChops.lighter(whole, frame.getchannel("A"))
    return whole.height - whole.point(lambda a: 255 * (a > 60)).getbbox()[1]


def likeness(part: np.ndarray, whole: np.ndarray) -> float:
    """The best normalized correlation of ``part`` anywhere in ``whole``."""
    part = part - part.mean()
    turned = part[::-1, ::-1]
    ones = np.ones_like(part)
    hit = fftconvolve(whole, turned, "same")
    mean = fftconvolve(whole, ones, "same")
    square = fftconvolve(whole**2, ones, "same")
    spread = np.sqrt(np.maximum(square - mean**2 / part.size, 1))
    return float((hit / (spread * np.linalg.norm(part))).max())


def head_size(lean: Image.Image, frames: list[Image.Image]) -> tuple[float, float]:
    """How large the head is in a loop beside the leaning picture, and how sure that is."""
    wholes = [np.pad(grey(frame, SMALL / UNIT), 24) for frame in frames]
    best = (0.0, 1.0)
    for size in SIZES:
        side = round(SMALL * size)
        head = grey(lean, side / lean.width)[
            : round(side * 0.72), round(side * 0.12) : round(side * 0.88)
        ]
        for whole in wholes:
            best = max(best, (likeness(head, whole), float(size)))
    return best[1], best[0]


def girl(name: str, drawings: Path, quality: int) -> tuple[dict, str]:
    """Writes her pictures; what is to be known of her loops, and how sure the sizes are."""
    target = GIRLS / name
    target.mkdir(parents=True, exist_ok=True)
    lean = Image.open(drawings / f"{name}-lean.webp").convert("RGBA")
    # The arms lie on the last row of the picture.
    left, _, right, bottom = (
        lean.getchannel("A").point(lambda a: 255 * (a > 60)).getbbox()
    )
    lean = ImageChops.offset(lean, 0, lean.height - bottom)
    lean.resize((LEAN, LEAN), Image.LANCZOS).save(
        target / "still.webp", quality=88, method=6
    )
    side = round(lean.width * 0.62)
    x, y = (left + right - side) // 2, round(lean.height * 0.2)
    lean.crop((x, y, x + side, y + side)).resize((FACE, FACE), Image.LANCZOS).save(
        target / "face.webp", quality=86, method=6
    )
    loops, said = {}, []
    for loop in LOOPS:
        clip = drawings / f"{name}-{loop}.webp"
        if not clip.exists():
            continue
        frames, ms = frames_of(clip)
        size, sure = head_size(lean, frames[::3])
        wide, high = frames[0].size
        sheet = Image.new("RGBA", (COLUMNS * wide, -(-len(frames) // COLUMNS) * high))
        for place, frame in enumerate(frames):
            sheet.paste(frame, (place % COLUMNS * wide, place // COLUMNS * high))
        sheet.save(target / f"{loop}.webp", quality=quality, method=6)
        up = highest(frames) / UNIT
        grow = min(1 / size, TALLEST / up)
        loops[loop] = {
            "columns": COLUMNS,
            "ms": ms,
            "width": round(grow * wide / UNIT, 3),
            "height": round(grow * high / UNIT, 3),
            "tall": round(grow * up, 3),
        }
        said.append(f"{loop} {1 / size:.2f} of {grow:.2f} ({sure:.2f})")
    return loops, ", ".join(said)


def animals(drawings: Path) -> None:
    said = {}
    for name in ("axolotl", "fish"):
        frames, ms = frames_of(drawings / f"{name}.webp")
        whole = frames[0].getchannel("A")
        for frame in frames:
            whole = ImageChops.lighter(whole, frame.getchannel("A"))
        area = whole.point(lambda a: 255 * (a > 40)).getbbox()
        width, height = area[2] - area[0], area[3] - area[1]
        size = (
            (round(ANIMAL * width / height), ANIMAL)
            if height > ANIMAL
            else (width, height)
        )
        row = Image.new("RGBA", (size[0] * len(frames), size[1]))
        for place, frame in enumerate(frames):
            row.paste(
                frame.crop(area).resize(size, Image.LANCZOS), (place * size[0], 0)
            )
        row.save(ANIMALS / f"{name}.webp", quality=84, method=6)
        said[name] = {"ms": ms, "width": size[0], "height": size[1]}
        print(name, size)
    write(ANIMALS / "animals.json", said)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("drawings", type=Path)
    parser.add_argument("names", nargs="*")
    parser.add_argument("--quality", type=int, default=75, help="of the loops")
    asked = parser.parse_args()
    drawings, names = asked.drawings, asked.names
    girls = json.loads(LOOKS.read_text(encoding="utf-8"))
    measured = GIRLS / "loops.json"
    loops = json.loads(measured.read_text("utf-8")) if measured.exists() else {}
    if not names:
        animals(drawings)
    for name in names or girls:
        loops[name], said = girl(name, drawings, asked.quality)
        print(name, said, flush=True)
    write(measured, {name: loops[name] for name in girls})


if __name__ == "__main__":
    main()
