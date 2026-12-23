"""The modules of KohakuTerrarium's own source, for tests that guard its imports."""

import ast
from collections.abc import Iterator
from pathlib import Path

SOURCE = Path(__file__).resolve().parents[2] / "src" / "kohakuterrarium"


def modules_naming(*words: str) -> Iterator[tuple[str, Path, ast.Module]]:
    """Name, file and syntax tree of every module whose text has one of ``words``."""
    for path in SOURCE.rglob("*.py"):
        text = path.read_text(encoding="utf-8")
        if any(word in text for word in words):
            parts = path.relative_to(SOURCE).with_suffix("").parts
            name = ".".join(("kohakuterrarium", *parts)).removesuffix(".__init__")
            yield name, path, ast.parse(text)
