"""Makes the pictures of ``src/assets/looks`` from those of KT: ``python tools/looks/make.py``.

The figures and the small animals are KT's own, in the sizes this site shows them. ``src/data/looks.json``
says of each look its colour and how its loops are played. A look that KT does not give at random is left out.
"""

import json
from pathlib import Path

from PIL import Image

SITE = Path(__file__).parents[2]
KT = SITE.parent / "src"
PICTURES = KT / "kohakuterrarium-frontend/src/features/looks/pictures"
LOOKS = KT / "kohakuterrarium/looks/looks.json"
OUT = SITE / "src/assets/looks"
LOOPS = ("work", "busy", "wait", "idle")
STILL = 320
FRAME = 232
ANIMAL = 72
# The one that is drawn large, made from the drawing beside this file.
LARGE = "sapphire"


def small(source: Path, target: str, size: tuple[int, int], quality: int) -> None:
    with Image.open(source) as picture:
        picture.convert("RGBA").resize(size, Image.LANCZOS).save(
            OUT / f"{target}.webp", quality=quality, alpha_quality=70, method=6
        )


def girl(name: str, loops: dict) -> dict:
    """Writes her pictures; how the loops among them are played."""
    source = PICTURES / "girls" / name
    small(source / "still.webp", name, (STILL, STILL), 84)
    small(source / "face.webp", f"{name}-face", (96, 96), 84)
    played = {}
    for loop in LOOPS:
        if loop not in loops:
            continue
        said = loops[loop]
        columns, rows = said["columns"], -(-len(said["ms"]) // said["columns"])
        high = round(FRAME * said["height"] / said["width"])
        size = (columns * FRAME, rows * high)
        small(source / f"{loop}.webp", f"{name}-{loop}", size, 60)
        played[loop] = {key: said[key] for key in ("columns", "ms", "width", "height")}
    return played


def animal(name: str, said: dict) -> dict:
    """Writes its row of frames, and the first of them alone."""
    count = len(said["ms"])
    width = round(ANIMAL * said["width"] / said["height"])
    small(
        PICTURES / f"animals/{name}.webp", f"{name}-swims", (width * count, ANIMAL), 76
    )
    with Image.open(OUT / f"{name}-swims.webp") as row:
        row.crop((0, 0, width, ANIMAL)).save(OUT / f"{name}.webp", quality=84, method=6)
    return {"ms": said["ms"], "width": width, "height": ANIMAL}


def read(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for old in OUT.glob("*.webp"):
        old.unlink()
    loops, animals = read(PICTURES / "girls/loops.json"), read(
        PICTURES / "animals/animals.json"
    )
    girls = {
        name: look for name, look in read(LOOKS).items() if look.get("given", True)
    }
    said = {
        "girls": {
            name: {"color": look["color"], "loops": girl(name, loops[name])}
            for name, look in girls.items()
        },
        "animals": {name: animal(name, one) for name, one in animals.items()},
    }
    small(Path(__file__).parent / f"{LARGE}.webp", f"{LARGE}-large", (960, 960), 84)
    text = json.dumps(said, separators=(",", ":")) + "\n"
    (SITE / "src/data/looks.json").write_text(text, encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
