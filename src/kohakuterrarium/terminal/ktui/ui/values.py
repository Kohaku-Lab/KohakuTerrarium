"""Prop values of kt.ui spec nodes, evaluated in a block's scope, and the styles they get."""

import re
from collections.abc import Sequence
from datetime import date
from typing import Any

from rich.cells import cell_len, set_cell_size

from kohakuterrarium.builtins.kt_ui.expr import ExprError, interpolate
from kohakuterrarium.builtins.kt_ui.values import to_display, truthy
from kohakuterrarium.utils.wording.language import system_language

# kt.ui tones → kohakutui theme roles
TONES = {
    "neutral": None,
    "info": "tool",
    "tip": "accent",
    "success": "ok",
    "warning": "attention",
    "danger": "danger",
}
_MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
_MARKS = re.compile(
    r"\*\*(?P<bold>.+?)\*\*|\*(?P<italic>[^*\s][^*]*)\*|`(?P<code>[^`]+)`"
    r"|\[(?P<name>[^\]]+)\]\((?P<url>[^)\s]+)\)"
)


def value(raw: Any, scope: dict[str, Any]) -> Any:
    """A prop with its ``{{ expr }}`` templates evaluated; a failing expression gives "?"."""
    if not isinstance(raw, str):
        return raw
    try:
        return interpolate(raw, scope)
    except ExprError:
        return "?"


def text(raw: Any, scope: dict[str, Any]) -> str:
    """A prop as display text ("" when unset)."""
    return to_display(value(raw, scope)) if raw is not None else ""


def items(raw: Any, scope: dict[str, Any]) -> list:
    """A list prop ([] when it is not one)."""
    got = value(raw, scope)
    return got if isinstance(got, list) else []


def number(raw: Any, scope: dict[str, Any]) -> float | None:
    """A numeric prop (None when it is not a number)."""
    got = value(raw, scope)
    return got if is_number(got) else None


def is_number(got: Any) -> bool:
    return isinstance(got, (int, float)) and not isinstance(got, bool)


def day(raw: Any, scope: dict[str, Any]) -> str:
    """A ``YYYY-MM-DD`` prop as the user writes a date; other text as it is."""
    got = text(raw, scope)
    try:
        when = date.fromisoformat(got)
    except ValueError:
        return got
    language = system_language()
    if language.startswith("zh") or language == "ja":
        return f"{when.year}年{when.month}月{when.day}日"
    if language == "ko":
        return f"{when.year}년 {when.month}월 {when.day}일"
    if language == "de":
        return f"{when.day}.{when.month}.{when.year}"
    return f"{_MONTHS[when.month - 1]} {when.day}, {when.year}"


def flag(raw: Any, scope: dict[str, Any]) -> bool:
    return truthy(value(raw, scope))


def options(raw: Any, scope: dict[str, Any]) -> list[dict[str, Any]]:
    """The choices of an input or a quiz as ``{"label", "value"}``."""
    out = []
    for item in items(raw, scope):
        if isinstance(item, dict):
            label = to_display(item.get("label", item.get("value")))
            out.append({"label": label, "value": item.get("value", item.get("label"))})
        else:
            out.append({"label": to_display(item), "value": item})
    return out


def tone_of(node: dict, default: str = "neutral") -> str | None:
    return TONES.get(node.get("tone", default))


def rich(source: str, **style: Any) -> list[dict[str, Any]]:
    """``source`` as text runs in ``style``, with its bold, italic, code and links drawn."""
    runs, at = [], 0
    for found in _MARKS.finditer(source):
        if found.start() > at:
            runs.append({"text": source[at : found.start()], **style})
        if found["bold"]:
            run = {"text": found["bold"], "bold": True}
        elif found["italic"]:
            run = {"text": found["italic"], "italic": True}
        elif found["code"]:
            run = {"text": found["code"], "tone": "code"}
        else:
            run = {"text": found["name"], "link": found["url"]}
        runs.append({**style, **run})
        at = found.end()
    if at < len(source) or not runs:
        runs.append({"text": source[at:], **style})
    return runs


def padded(texts: Sequence[str], right: bool = False) -> list[str]:
    """``texts`` filled up to the columns of the longest one."""
    width = max(map(cell_len, texts), default=0)
    if right:
        return [" " * (width - cell_len(t)) + t for t in texts]
    return [set_cell_size(t, width) for t in texts]


__all__ = [
    "TONES",
    "flag",
    "is_number",
    "items",
    "number",
    "options",
    "padded",
    "rich",
    "text",
    "tone_of",
    "value",
]
