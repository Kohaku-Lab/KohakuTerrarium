"""Whether the program in the seat is the one of this KohakuTerrarium."""

import hashlib
from functools import cache
from pathlib import Path

COMPUTER = Path(__file__).parents[2]


@cache
def fingerprint() -> str:
    """A short name of the code this process runs; it changes with every file of it."""
    whole = hashlib.sha256()
    for path in sorted(COMPUTER.rglob("*.py")):
        whole.update(path.relative_to(COMPUTER).as_posix().encode() + b"\0")
        whole.update(path.read_bytes() + b"\0")
    return whole.hexdigest()[:12]
