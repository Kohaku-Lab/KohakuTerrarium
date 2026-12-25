"""Write down which test files one of several CI jobs runs.

The jobs that share a tier each take a part of its files, and every file is in exactly
one part. How long a file takes is guessed from its size, so there is no list to keep.
"""

import argparse
import re
from pathlib import Path

# A byte of an integration test takes about twice as long as one of a unit test.
WEIGHTS = {"integration": 2}


def files_of(folders: list[Path], without: list[Path]) -> list[Path]:
    """Every test file in ``folders``, but for the files and folders ``without``."""
    found = {file for folder in folders for file in folder.rglob("test_*.py")}
    left_out = set(without)
    return sorted(file for file in found if not left_out & {file, *file.parents})


def weight(file: Path) -> int:
    factor = max(WEIGHTS.get(name, 1) for name in file.parts)
    return file.stat().st_size * factor


def split(files: list[Path], count: int) -> list[list[Path]]:
    """``files`` in ``count`` parts of about the same weight."""
    parts: list[list[Path]] = [[] for _ in range(count)]
    weights = [0] * count
    for size, file in sorted(((weight(one), one) for one in files), reverse=True):
        lightest = weights.index(min(weights))
        parts[lightest].append(file)
        weights[lightest] += size
    return [sorted(part) for part in parts]


def part_of(text: str) -> tuple[int, int]:
    """``2-of-5`` as numbers."""
    match = re.fullmatch(r"(\d+)-of-(\d+)", text)
    if match is None or not 1 <= int(match[1]) <= int(match[2]):
        raise argparse.ArgumentTypeError(f"not a part: {text!r}, expected 2-of-5")
    return int(match[1]), int(match[2])


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("part", type=part_of, help="Such as 2-of-5.")
    parser.add_argument("folders", type=Path, nargs="+")
    parser.add_argument("--without", type=Path, nargs="+", default=[])
    parser.add_argument(
        "--to", type=Path, required=True, help="The list; pytest reads it as @FILE."
    )
    args = parser.parse_args()

    number, count = args.part
    files = files_of(args.folders, args.without)
    mine = split(files, count)[number - 1]
    if not mine:
        parser.error(f"part {number} of {count} has none of the {len(files)} files")
    lines = "".join(f"{file.as_posix()}\n" for file in mine)
    args.to.write_text(lines, encoding="utf-8")
    print(f"{len(mine)} of {len(files)} test files")


if __name__ == "__main__":
    main()
