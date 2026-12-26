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
    "version": 3,
    "by": "Kohaku-Lab",
    "license": "CC BY 4.0",
    "link": "https://creativecommons.org/licenses/by/4.0/",
    "licenses": {
        "kohaku": {
            "license": "CC BY-NC-SA 4.0",
            "link": "https://creativecommons.org/licenses/by-nc-sa/4.0/",
        }
    },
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


def licences(rows: list[dict]) -> dict[str, bytes]:
    """The file of each licence, with the pictures it is about."""
    hers = [row["file"] for row in rows if "kohaku" in row["who"]]
    others = [row["file"] for row in rows if row["file"] not in hers]
    return {
        name: (HERE / "licences" / name)
        .read_text(encoding="utf-8")
        .format(count=len(files), files="\n".join(f"- `{file}`" for file in files))
        .encode()
        for name, files in (("LICENSE.md", others), ("LICENSE-kohaku.md", hers))
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pictures", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    said = pack(read("kohaku.yaml"), read("moods.yaml"), read("names.yaml"))
    files = {
        "stickers.json": json.dumps(said, ensure_ascii=False, indent=1).encode(),
        **licences(said["stickers"]),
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
                zipfile.ZIP_STORED if name.endswith(".webp") else zipfile.ZIP_DEFLATED
            )
            out.writestr(info, content)
    content = args.out.read_bytes()
    print(f"{len(said['stickers'])} stickers, BYTES = {len(content)}")
    print(f'SHA256 = "{hashlib.sha256(content).hexdigest()}"')


if __name__ == "__main__":
    main()
