"""A small sticker pack: a hug, and somebody tired, each with a transparent ground."""

import hashlib
import io
import json
import zipfile
from pathlib import Path

from PIL import Image, ImageDraw

from kohakuterrarium.stickers.offer import VERSION

HUG = "[sticker: Cat hugs you]"
TIRED = "[sticker: Dog is tired]"


def write_pack(folder: Path, **more: object) -> None:
    """Put the pack into ``folder``; ``more`` goes into its file."""
    folder.mkdir(parents=True)
    said = {
        "title": "Two friends",
        "license": "CC0",
        "version": 1,
        "words": {"love": ["hug", "love", "抱抱"], "tired": ["tired", "sleepy"]},
        "stickers": [
            {
                "file": "cat.webp",
                "who": ["cat"],
                "says": {"en": "Cat hugs you", "zh-TW": "貓抱抱你"},
                "find": ["love"],
            },
            {
                "file": "dog.webp",
                "who": ["dog"],
                "says": {"en": "Dog is tired"},
                "find": ["tired"],
            },
        ],
        **more,
    }
    (folder / "stickers.json").write_text(json.dumps(said), encoding="utf-8")
    for name, colour in (("cat", "orange"), ("dog", "brown")):
        picture = Image.new("RGBA", (480, 480))
        ImageDraw.Draw(picture).ellipse((90, 90, 390, 390), fill=colour)
        picture.save(folder / f"{name}.webp")


def packed(folder: Path) -> tuple[bytes, str]:
    """The pack in the place of KT's own, as a zip file, and its SHA-256."""
    write_pack(folder, version=VERSION)
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as archive:
        for file in folder.iterdir():
            archive.write(file, file.name)
    return out.getvalue(), hashlib.sha256(out.getvalue()).hexdigest()
