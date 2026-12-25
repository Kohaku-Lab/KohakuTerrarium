"""Builds KT's own sticker pack: build.py PICTURES OUT

PICTURES holds one ``<id>.webp`` for each sticker of ``kohaku.yaml``. OUT gets the zip
that a KT fetches, the same bytes for the same content; its size and SHA-256 are printed
for ``kohakuterrarium/stickers/offer.py``.
"""

import argparse
import hashlib
import json
import zipfile
from pathlib import Path

import yaml

HERE = Path(__file__).parent
LANGUAGES = ("en", "zh-TW", "zh-CN", "ja", "ko", "de")
ABOUT = {
    "title": "Kohaku",
    "version": 2,
    "by": "Kohaku-Lab",
    "license": "CC BY 4.0",
    "link": "https://creativecommons.org/licenses/by/4.0/",
}
WHEN = (2026, 1, 1, 0, 0, 0)


def words_of(moods: dict) -> dict[str, list[str]]:
    """Every word of a mood in one list, whatever the language."""
    return {
        mood: list(
            dict.fromkeys(
                word.strip() for text in said.values() for word in str(text).split(",")
            )
        )
        for mood, said in moods.items()
    }


def read(name: str) -> dict:
    return yaml.safe_load((HERE / name).read_text(encoding="utf-8"))


def pack(stickers: dict, moods: dict, names: dict) -> dict:
    rows, seen = [], {}
    for name, said in stickers.items():
        unknown = set(said["moods"]) - moods.keys()
        if unknown:
            raise SystemExit(f"{name}: no such mood: {sorted(unknown)}")
        says = {language: said[language] for language in LANGUAGES}
        for text in says.values():
            if seen.setdefault(text, name) != name:
                raise SystemExit(f"{name} and {seen[text]} say the same: {text}")
        rows.append(
            {
                "file": f"{name}.webp",
                "who": said["who"],
                "says": says,
                "find": said["moods"],
            }
        )
    return {**ABOUT, "names": names, "words": words_of(moods), "stickers": rows}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pictures", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    said = pack(read("kohaku.yaml"), read("moods.yaml"), read("names.yaml"))
    files = {
        "stickers.json": json.dumps(said, ensure_ascii=False, indent=1).encode(),
        **{
            row["file"]: (args.pictures / row["file"]).read_bytes()
            for row in said["stickers"]
        },
    }
    with zipfile.ZipFile(args.out, "w", zipfile.ZIP_DEFLATED) as out:
        for name, content in files.items():
            info = zipfile.ZipInfo(name, WHEN)
            info.create_system = 3
            info.compress_type = (
                zipfile.ZIP_DEFLATED if name.endswith(".json") else zipfile.ZIP_STORED
            )
            out.writestr(info, content)
    content = args.out.read_bytes()
    print(f"{len(said['stickers'])} stickers, BYTES = {len(content)}")
    print(f'SHA256 = "{hashlib.sha256(content).hexdigest()}"')


if __name__ == "__main__":
    main()
