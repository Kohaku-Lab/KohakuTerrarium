"""Builds the pictures of KT's own looks from the drawings:
build.py DRAWINGS [NAME...] [--acts FOLDER] [--quality N]
build.py --terminal: only the small pictures for ktui, from those of the page

``looks.json`` of ``kohakuterrarium.looks`` says who there is. Each of them gets her leaning picture, her
face and one sheet per loop. Beside a loop stands in ``loops.json`` how large it is drawn, in sizes of the
leaning picture, so that the head keeps its size: ``width`` and ``height`` of a frame
and ``tall``, how high the drawing in it reaches. ``again`` of the loop ``work`` says after
which frame her hands may go on with which one, so that they work without the little event
in it. The animals become one row of frames.
"""

import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageChops, ImageSequence
from scipy.signal import fftconvolve

ROOT = Path(__file__).parents[2]
LOOKS = ROOT / "src/kohakuterrarium/looks/looks.json"
TERMINAL = LOOKS.parent / "small"
PICTURES = ROOT / "src/kohakuterrarium-frontend/src/features/looks/pictures"
GIRLS = PICTURES / "girls"
ANIMALS = PICTURES / "animals"
LOOPS = ("work", "busy", "wait", "idle", "sleep")
COLUMNS = 4
LEAN = 480
FACE = 96
ANIMAL = 176
# How wide the picture for a terminal is, where a pixel is half a cell.
NARROW = 64
# The side of the pictures while heads are compared, and the sizes tried.
SMALL = 104
SIZES = np.arange(0.5, 1.13, 0.02)
# This many px of a loop are as long as the side of the leaning picture before it grows.
UNIT = 312
# No loop reaches higher than this, in sizes of the leaning picture.
TALLEST = 1.35
# The acts of one picture: how high she is in it, in sizes of the leaning picture, and
# where the middle of her head is. Those beside ``sleep`` stand in ``looks.json`` too.
ACTS = {
    "aquamarine": {"float": (1.05, 0.423), "rain": (1.2, 0.366), "sleep": (0.9, 0.5)},
    "black-jade": {"melon": (0.95, 0.425), "sleep": (0.93, 0.5), "tea": (0.93, 0.627)},
    "celestite": {
        "cold": (0.96, 0.375),
        "kotatsu": (0.96, 0.615),
        "sleep": (0.88, 0.5),
    },
    "coral": {"burger": (1.0, 0.571), "hearts": (1.08, 0.676), "sleep": (0.72, 0.5)},
    "fluorite": {"hammer": (0.96, 0.384), "sleep": (0.9, 0.5), "steal": (1.14, 0.5)},
    "iolite": {"ball": (0.97, 0.468), "read": (0.92, 0.591), "sleep": (0.87, 0.5)},
    "jade": {"comfort": (1.0, 0.611), "serve": (0.96, 0.661), "sleep": (0.94, 0.5)},
    "kohaku": {
        "bread": (0.8, 0.36),
        "cake": (0.92, 0.556),
        "cry": (0.98, 0.496),
        "fan": (0.92, 0.603),
        "heart": (1.1, 0.504),
        "sulk": (1.12, 0.389),
    },
    "kt": {"flop": (0.86, 0.367), "puzzle": (0.9, 0.587)},
    "lapis": {"blanket": (0.88, 0.426), "music": (0.95, 0.58), "sleep": (0.9, 0.5)},
    "moss-agate": {"sleep": (0.86, 0.5), "stack": (1.2, 0.485), "water": (1.08, 0.568)},
    "obsidian": {"rage": (1.1, 0.5), "sleep": (0.8, 0.5)},
    "onyx": {"ghost": (0.98, 0.46), "melt": (0.95, 0.5), "sleep": (0.82, 0.5)},
    "opal": {"sleep": (0.82, 0.5), "tears": (0.94, 0.461), "wonder": (0.94, 0.458)},
    "rubellite": {"huff": (1.0, 0.62), "sleep": (0.95, 0.5)},
    "sapphire": {"cheer": (1.1, 0.48), "search": (0.94, 0.597), "sleep": (0.82, 0.5)},
    "shell": {"hide": (0.9, 0.636), "plead": (1.04, 0.613), "sleep": (1.1, 0.5)},
    "sunstone": {"cocoa": (1.1, 0.51), "sleep": (0.9, 0.5), "thumb": (1.0, 0.494)},
    "taaffeite": {"cheer": (0.95, 0.47), "shades": (0.94, 0.616), "sleep": (0.86, 0.5)},
}
# Px of the size of the leaning picture in them.
ACT = 400
# The frames after which her hands may begin anew, and those they may go on with.
HANDS_END = (4, 5, 6, 7)
HANDS_GO_ON = (0, 1, 13, 14, 15)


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


def again(frames: list[Image.Image]) -> list[int]:
    """The frame after which her hands go on with an earlier one, and that one."""
    small = [
        np.asarray(frame.resize((90, 90), Image.LANCZOS).convert("RGBa")).astype(float)
        for frame in frames
    ]
    pairs = [(a, b) for a in HANDS_END for b in HANDS_GO_ON]
    return list(min(pairs, key=lambda p: np.abs(small[p[0]] - small[p[1]]).mean()))


def act(picture: Image.Image, size: float, middle: float) -> tuple[Image.Image, dict]:
    """An act of one picture with the head in the middle, and what the page has to know."""
    high = round(ACT * size)
    wide = round(picture.width * high / picture.height)
    half = round(wide * max(middle, 1 - middle))
    frame = Image.new("RGBA", (2 * half, high))
    left = half - round(wide * middle)
    frame.paste(picture.resize((wide, high), Image.LANCZOS), (left, 0))
    said = {"width": round(2 * half / ACT, 3), "height": size, "tall": size}
    return frame, {"columns": 1, "ms": [1000], **said}


def girl(name: str, asked: argparse.Namespace) -> tuple[dict, str]:
    """Writes her pictures; what is to be known of her loops, and how sure the sizes are."""
    drawings, quality = asked.drawings, asked.quality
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
        if loop == "work":
            loops[loop]["again"] = again(frames)
        said.append(f"{loop} {1 / size:.2f} of {grow:.2f} ({sure:.2f})")
    for one, (size, middle) in ACTS[name].items():
        picture = Image.open(asked.acts / f"{name}-{one}.png").convert("RGBA")
        frame, loops[one] = act(picture, size, middle)
        frame.save(target / f"{one}.webp", quality=80, method=6)
    return loops, ", ".join(said)


def terminal(name: str) -> None:
    """Writes her picture for a terminal, without the empty space around her."""
    with Image.open(GIRLS / name / "still.webp") as still:
        still = still.convert("RGBA")
    area = still.getchannel("A").point(lambda a: 255 * (a > 60)).getbbox()
    still = still.crop(area)
    size = (NARROW, round(NARROW * still.height / still.width))
    TERMINAL.mkdir(exist_ok=True)
    still.resize(size, Image.LANCZOS).save(
        TERMINAL / f"{name}.webp", lossless=True, method=6
    )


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
    parser.add_argument("drawings", type=Path, nargs="?")
    parser.add_argument("names", nargs="*")
    parser.add_argument("--quality", type=int, default=75, help="of the loops")
    parser.add_argument("--acts", type=Path, help="where NAME-ACT.png are")
    parser.add_argument("--terminal", action="store_true")
    asked = parser.parse_args()
    if asked.terminal:
        for name in json.loads(LOOKS.read_text(encoding="utf-8")):
            terminal(name)
        return
    if asked.drawings is None:
        parser.error("where are the drawings?")
    asked.acts = asked.acts or asked.drawings.parent / "acts"
    drawings, names = asked.drawings, asked.names
    girls = json.loads(LOOKS.read_text(encoding="utf-8"))
    measured = GIRLS / "loops.json"
    loops = json.loads(measured.read_text("utf-8")) if measured.exists() else {}
    if not names:
        animals(drawings)
    for name in names or girls:
        loops[name], said = girl(name, asked)
        terminal(name)
        print(name, said, flush=True)
    write(measured, {name: loops[name] for name in girls})


if __name__ == "__main__":
    main()
