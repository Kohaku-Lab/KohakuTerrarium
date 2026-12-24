"""A module's options as form fields, and the answers as values."""

import json
from math import isfinite
from typing import Any

from kohakuterrarium.builtins.ktui.format import one_line
from kohakuterrarium.builtins.ktui.words import say
from kohakuterrarium.builtins.module_words import ModuleWords

NUMBERS = {"int": int, "float": float, "number": float}
TEXTS = ("string", "text")
NO_VALUE = object()


def plain(text: Any, limit: int) -> str:
    """A docstring's words on one line, without its code marks."""
    return one_line(str(text or "").replace("``", ""), limit)


def field(key: str, spec: dict, value: Any, words: ModuleWords) -> dict:
    """The form field of one option: a choice for a switch or a list of values, else text."""
    kind = str(spec.get("type", "string"))
    doc = words.option(key, "doc") or spec.get("doc") or spec.get("description")
    label = words.option(key, "label") or str(spec.get("label") or key)
    made = {
        "name": key,
        "label": label,
        "value": shown(spec, value),
        "hint": plain(doc, 160),
    }
    if kind in ("enum", "bool"):
        if kind == "bool":
            values = [{"label": say(v), "value": v} for v in ("on", "off")]
        else:
            named = spec.get("labels") or {}
            values = [
                {"label": words.value(key, v) or str(named.get(v) or v), "value": v}
                for v in map(str, spec.get("values") or [])
            ]
        blank = [] if made["value"] else [""]
        made |= {"control": "select", "options": [*blank, *values]}
    elif kind not in NUMBERS and kind not in TEXTS and not _is_words(spec):
        made["label"] = say("{key} (json)", key=label)
    return made


def shown(spec: dict, value: Any) -> str:
    """A value as the user types it."""
    kind = str(spec.get("type", "string"))
    if value is None:
        return ""
    if kind == "bool":
        return "on" if value else "off"
    if kind == "enum" or kind in NUMBERS or kind in TEXTS:
        return str(value)
    if _is_words(spec) and not any("," in str(v) or v != str(v).strip() for v in value):
        return ", ".join(map(str, value))
    return json.dumps(value, ensure_ascii=False)


def parse(spec: dict, text: str) -> Any:
    """What was typed as the option's value; raises ``ValueError`` saying what it takes.
    Emptied it is the default, :data:`NO_VALUE` when it has none."""
    kind = str(spec.get("type", "string"))
    text = text.strip()
    if not text and not _is_words(spec):
        return spec["default"] if "default" in spec else NO_VALUE
    if kind in NUMBERS:
        return _number(kind, spec, text)
    if kind == "bool":
        return text == "on"
    if kind == "enum" or kind in TEXTS:
        return text
    if _is_words(spec) and not text.startswith("["):
        return [word.strip() for word in text.split(",") if word.strip()]
    try:
        value = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ValueError(
            say("not JSON: {why} at {at}", why=exc.msg, at=exc.colno)
        ) from None
    wanted = {"list": list, "dict": dict, "object": dict}.get(kind)
    if wanted is not None and not isinstance(value, wanted):
        raise ValueError(
            say(
                say("takes a JSON list")
                if wanted is list
                else say("takes a JSON object")
            )
        )
    return value


def _is_words(spec: dict) -> bool:
    """A list of plain words, typed with commas between them."""
    return spec.get("type") == "list" and spec.get("item_type") == "string"


def _number(kind: str, spec: dict, text: str) -> int | float:
    low, high = spec.get("min"), spec.get("max")
    try:
        value = NUMBERS[kind](text)
    except ValueError:
        value = None
    fits = value is not None and isfinite(value) and (low is None or value >= low)
    if not fits or (high is not None and value > high):
        what = say("takes a whole number") if kind == "int" else say("takes a number")
        if low is not None:
            what += " from {low}"
        if high is not None:
            what += " to {high}"
        raise ValueError(say(what, low=low, high=high))
    return value
