"""Write the component and word table of ``kt.ui`` for the web page.

``builtins/kt_ui/components.py`` and ``builtins/kt_ui/markup/words.py`` are the one place
where components, their props and the other names for them stand; the page reads them from
``ktui/table.json``. Run it after a change of either; ``--check`` only compares.
"""

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from kohakuterrarium.builtins.kt_ui.markup.words import table

TARGET = (
    Path(__file__).resolve().parents[1]
    / "src/kohakuterrarium-frontend/src/features/chat/widgets/ktui/markup/table.json"
)


def written(content: dict[str, Any]) -> str:
    """``content`` as JSON with one line for each entry of its tables."""
    parts = []
    for name, part in content.items():
        if isinstance(part, dict):
            lines = (f"    {_line(key)}: {_line(value)}" for key, value in part.items())
            parts.append(f"  {_line(name)}: {{\n" + ",\n".join(lines) + "\n  }")
        else:
            parts.append(f"  {_line(name)}: {_line(part)}")
    return "{\n" + ",\n".join(parts) + "\n}\n"


def _line(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="compare, write nothing")
    check = parser.parse_args().check
    text = written(table())
    if check:
        return int(TARGET.read_text(encoding="utf-8") != text)
    TARGET.write_text(text, encoding="utf-8", newline="\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
