"""The usage document of a function as it stands in a system prompt."""

import re
from typing import Any

_ROW = re.compile(r"^\| `?(?P<arg>\w+)`? \|.*\n?", re.MULTILINE)
_TABLE = re.compile(
    r"^#+ Arguments\n\n(?P<head>\|[^\n]*\n\| ?---[^\n]*\n)(?P<rows>(?:\|[^\n]*(?:\n|\Z))*)\n*",
    re.MULTILINE,
)
_HEADING = re.compile(r"^(#+ )", re.MULTILINE)
_FENCED = re.compile(r"(^```.*?^```$)", re.MULTILINE | re.DOTALL)


def beside_schema(doc: str, parameters: dict[str, Any]) -> str:
    """``doc`` for a model that has the schema: with the arguments it does not explain."""
    bare = {
        name
        for name, about in (parameters.get("properties") or {}).items()
        if not (isinstance(about, dict) and about.get("description"))
    }

    def unexplained(row: re.Match) -> str:
        return row[0] if row["arg"] in bare else ""

    def shorter(table: re.Match) -> str:
        rows = _ROW.sub(unexplained, table["rows"])
        return table[0].replace(table["rows"], rows) if rows.strip() else ""

    return _TABLE.sub(shorter, doc)


def below_heading(doc: str) -> str:
    """``doc`` with its headings two levels down, to stand below a ``##`` heading."""
    parts = _FENCED.split(doc)
    parts[::2] = [_HEADING.sub(r"##\1", part) for part in parts[::2]]
    return "".join(parts)
