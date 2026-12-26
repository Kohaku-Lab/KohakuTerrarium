"""Write ``llm/voice/written/characters.txt``: Simplified and Traditional characters.

python scripts/chinese_characters.py OPENCC_TAG

The tables are those of OpenCC (https://github.com/BYVoid/OpenCC, Apache-2.0). Of its
phrases only those are kept that differ from one character after the other.
"""

import sys
from pathlib import Path

import httpx

OUT = Path(__file__).parents[1] / "src/kohakuterrarium/llm/voice/written/characters.txt"
SOURCE = "https://raw.githubusercontent.com/BYVoid/OpenCC/{tag}/data/dictionary/{name}"
HEAD = """\
# Simplified and Traditional Chinese, as Taiwan writes it; by scripts/chinese_characters.py
# from the dictionaries of OpenCC {tag} (https://github.com/BYVoid/OpenCC), Apache-2.0.
"""


def read(tag: str, name: str) -> dict[str, str]:
    """A dictionary of OpenCC with the first of the words it gives."""
    answer = httpx.get(SOURCE.format(tag=tag, name=name), follow_redirects=True)
    answer.raise_for_status()
    rows = (line.split("\t") for line in answer.text.splitlines() if "\t" in line)
    return {row[0]: row[1].split(" ")[0] for row in rows if not row[0].startswith("#")}


def each(text: str, table: dict[str, str]) -> str:
    return "".join(table.get(one, one) for one in text)


def differing(
    phrases: dict[str, str], single: dict[str, str], after: dict[str, str]
) -> dict[str, str]:
    """The phrases that ``single`` alone would write differently."""
    wanted = {short: each(long, after) for short, long in phrases.items()}
    return {k: v for k, v in sorted(wanted.items()) if each(k, single) != v}


def main() -> None:
    [tag] = sys.argv[1:]
    # Everybody writes 台灣, though the dictionary has 臺灣.
    taiwan = {**read(tag, "TWVariants.txt"), "臺": "台"}
    first = {**{one: one for one in taiwan}, **read(tag, "STCharacters.txt")}
    to_traditional = {
        one: each(other, taiwan)
        for one, other in first.items()
        if one != each(other, taiwan)
    }
    to_simplified = read(tag, "TSCharacters.txt")
    # What Taiwan writes is one more form of a Traditional character.
    for usual, here in taiwan.items():
        to_simplified.setdefault(here, to_simplified.get(usual, usual))
    to_simplified = {k: v for k, v in to_simplified.items() if k != v}
    parts = {
        "traditional": to_traditional
        | differing(read(tag, "STPhrases.txt"), to_traditional, taiwan),
        "simplified": to_simplified
        | differing(read(tag, "TSPhrases.txt"), to_simplified, {}),
    }
    lines = [HEAD.format(tag=tag)]
    for name, table in parts.items():
        lines.append(f"[{name}]\n")
        lines += [f"{one}\t{other}\n" for one, other in table.items()]
    OUT.write_text("".join(lines), encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
