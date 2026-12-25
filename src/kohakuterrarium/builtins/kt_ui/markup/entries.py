"""The entries of a list prop, in the shapes models write them, as the drawing reads them.

``steps``, ``kv``, ``timeline`` and the others hold objects with fixed keys (``ENTRIES`` in
``words.py``). An entry may also be a text, a pair, an object with other words for its keys,
or an element inside the component. ``ktui/markup/entries.js`` does the same.
"""

from collections.abc import Callable
from typing import Any

from kohakuterrarium.builtins.kt_ui.components import (
    COLUMN_FORMATS,
    COMPONENTS,
    STEP_STATUS,
)
from kohakuterrarium.builtins.kt_ui.expr import UNNAMED, template_expression
from kohakuterrarium.builtins.kt_ui.markup.lex import Element, Words
from kohakuterrarium.builtins.kt_ui.markup.values import display, number_of, split_list
from kohakuterrarium.builtins.kt_ui.markup.words import ENTRIES, choice, plain

_TONES = COMPONENTS["badge"].props["tone"].choices
# What the first and second value of an entry without keys are.
_PAIR = {
    "field": ("label", "value"),
    "option": ("value", "label"),
    "column": ("key", "label"),
    "step": ("title", "detail"),
    "event": ("title", "detail"),
    "node": ("label", "children"),
    "picture": ("src", "caption"),
    "side": ("title", "pros"),
    "series": ("name", "data"),
    "question": ("question", "options"),
}
# Where the words inside an element go: the first of these that has no value yet.
_WORDS = {
    **_PAIR,
    "option": ("label",),
    "column": ("label",),
    "node": ("label", "badge"),
    "picture": ("caption",),
    "side": ("title", "verdict"),
    "series": ("data",),
}
_LISTS = {"side": ("pros", "cons"), "series": ("data",), "question": ("options",)}
_ALIGN = {
    "left": "left",
    "start": "left",
    "center": "center",
    "right": "right",
    "end": "right",
}


def is_template(value: Any) -> bool:
    return isinstance(value, str) and template_expression(value) is not None


def _is_dict_of_entries(shape: str, value: dict) -> bool:
    """Whether an object stands for the whole list and not for its one entry."""
    main = _PAIR[shape]
    keys = {_key(shape, k) for k in value}
    return not keys & set(main[:1]) and not (shape == "field" and "value" in keys)


def _key(shape: str, key: str) -> str:
    known = ENTRIES[shape]
    if key in known.values():
        return key
    short = plain(key)
    return short if short in known.values() else known.get(short, key)


def entries(shape: str, value: Any) -> list:
    """The entries of the shape ``shape`` that ``value`` holds."""
    if isinstance(value, dict):
        if not _is_dict_of_entries(shape, value):
            value = [value]
        else:
            return [_from_pair(shape, k, v) for k, v in value.items()]
    if not isinstance(value, list):
        value = [value]
    if shape == "series" and value:
        value = _series_list(value)
    out: list = []
    for item in value:
        if (
            shape == "field"
            and isinstance(item, dict)
            and _is_dict_of_entries(shape, item)
        ):
            out += [_from_pair(shape, k, v) for k, v in item.items()]
        elif isinstance(item, list) and item and all(isinstance(v, dict) for v in item):
            # entries with one pair of brackets too many
            out += entries(shape, item)
        elif item is not None:
            out.append(entry(shape, item))
    return out


def _from_pair(shape: str, key: str, value: Any) -> Any:
    first, second = _PAIR[shape]
    if shape == "event":
        first, second = "date", "title"
    if shape == "node" and not isinstance(value, (list, dict)):
        return entry(shape, {first: key, **({"badge": value} if value else {})})
    if isinstance(value, dict) and shape not in ("node", "field"):
        return entry(shape, {first: key, **value})
    return entry(shape, {first: key, second: value})


def entry(shape: str, item: Any) -> Any:
    """One entry, put right."""
    if isinstance(item, list):
        names = _PAIR[shape]
        if shape == "event" and len(item) > 2:
            names = ("date", "title", "detail")
        item = dict(zip(names, item))
    if not isinstance(item, dict):
        return _from_text(shape, item)
    out: dict[str, Any] = {}
    for key, value in item.items():
        known = _key(shape, key)
        if key != UNNAMED and value is not None and (known == key or known not in out):
            if known == key or known not in item:
                out[known] = value
    if UNNAMED in item:
        free = [name for name in _PAIR[shape] if name not in out]
        if free:
            out[free[0]] = item[UNNAMED]
    return _FINISH[shape](out) if shape in _FINISH else out


def _from_text(shape: str, item: Any) -> Any:
    if shape == "field":
        label, colon, value = str(display(item)).partition(":")
        if not colon:
            label, colon, value = str(display(item)).partition("：")
        return {
            "label": label.strip() if colon else "",
            "value": value.strip() if colon else item,
        }
    if shape == "side":
        return {"title": display(item)}
    if shape == "question":
        return {"question": display(item)}
    if shape in ("step", "event", "node", "picture") and not isinstance(item, str):
        return display(item)
    return item


def texts(value: Any) -> list[str]:
    """``value`` as a list of texts."""
    if isinstance(value, str):
        value = split_list(value) if "\n" in value or ";" in value else [value]
    if not isinstance(value, list):
        value = [value]
    return [display(v) for v in value if v is not None]


def _shown(out: dict, *keys: str) -> None:
    for key in keys:
        if key in out and not isinstance(out[key], str):
            value = out[key]
            out[key] = (
                "; ".join(texts(value)) if isinstance(value, list) else display(value)
            )


def _worded(out: dict, key: str, choices: tuple[str, ...]) -> None:
    if key in out and not is_template(out[key]):
        found = choice(key, out[key], choices)
        if found is None:
            out.pop(key)
        else:
            out[key] = found


def _field(out: dict) -> dict:
    if "label" not in out or "value" not in out:
        rest = [k for k in out if k not in ("label", "value")]
        if "label" not in out and "value" not in out and len(rest) == 1:
            return {"label": rest[0], "value": out[rest[0]]}
        out.setdefault("label", "")
        out.setdefault("value", "")
    if isinstance(out["value"], list):
        out["value"] = display(out["value"])
    return out


def _option(out: dict) -> dict:
    if "value" not in out:
        out["value"] = out.get("label", "")
    return out


def _column(out: dict) -> dict:
    if "key" not in out:
        out["key"] = out.get("label", "")
    _worded(out, "format", COLUMN_FORMATS)
    align = _ALIGN.get(str(out.pop("align", "")).lower())
    if align:
        out["align"] = align
    digits = out.get("digits")
    if isinstance(digits, str):
        digits = number_of(digits)
    if isinstance(digits, int) and not isinstance(digits, bool) and 0 <= digits <= 10:
        out["digits"] = digits
    else:
        out.pop("digits", None)
    return out


def _step(out: dict) -> dict:
    _shown(out, "title", "detail", "date")
    if "title" not in out:
        out["title"] = out.pop("detail", "")
    if isinstance(out.get("status"), bool):
        out["status"] = "done" if out["status"] else "todo"
    _worded(out, "status", STEP_STATUS)
    _worded(out, "tone", _TONES)
    return out


def _node(out: dict) -> dict:
    _shown(out, "label", "badge")
    out.setdefault("label", "")
    if "children" in out:
        inside = out["children"]
        if inside:
            out["children"] = entries("node", inside)
        else:
            out.pop("children")
    return out


def _picture(out: dict) -> dict:
    _shown(out, "caption", "alt")
    return out


def _side(out: dict) -> dict:
    _shown(out, "title", "verdict")
    out.setdefault("title", "")
    for key in ("pros", "cons"):
        if key in out:
            out[key] = texts(out[key])
    return out


def _series(out: dict) -> dict:
    out.setdefault("name", "")
    out["data"] = numbers(out.get("data", []))
    return out


_FINISH: dict[str, Callable[[dict], dict]] = {
    "field": _field,
    "option": _option,
    "column": _column,
    "step": _step,
    "event": _step,
    "node": _node,
    "picture": _picture,
    "side": _side,
    "series": _series,
}


def numbers(value: Any) -> Any:
    """The data of a series, with the numbers among its texts as numbers."""
    if isinstance(value, str) and not is_template(value):
        value = split_list(value)
    if not isinstance(value, list):
        return value if isinstance(value, str) else [value]
    out = []
    for item in value:
        found = number_of(item) if isinstance(item, str) else None
        out.append(item if found is None else found)
    return out


def _series_list(value: list) -> list:
    """One series written as its bare data."""
    if any(isinstance(v, dict) for v in value):
        return value
    if all(isinstance(v, list) for v in value):
        return [{"name": "", "data": v} for v in value]
    return [{"name": "", "data": value}]


# -- entries written as elements --------------------------------------------------------------


class Children:
    """Reads the elements inside a component as its entries. ``value_of`` gives the value
    of an attribute and ``words_of`` the text inside an element."""

    def __init__(self, value_of: Callable, words_of: Callable) -> None:
        self.value_of = value_of
        self.words_of = words_of

    def entries(self, shape: str, children: list) -> list:
        out = []
        for child in children:
            if isinstance(child, Words):
                out += [entry(shape, line) for line in split_list(child.text)]
                continue
            named = _key(shape, child.name)
            if not child.attrs and _holds_entries(shape, child, named):
                out += self.entries(shape, child.children)
            else:
                out.append(entry(shape, self.entry(shape, child)))
        return out

    def entry(self, shape: str, node: Element) -> dict:
        out: dict[str, Any] = {}
        for attr in node.attrs:
            if (value := self.value_of(attr)) is not None:
                out[_key(shape, attr.name)] = value
        words = ""
        for child in node.children:
            if isinstance(child, Words):
                words += child.text
                continue
            key = _key(shape, child.name)
            if shape == "node" and key not in ("label", "badge"):
                inside = child.children if key == "children" else [child]
                out.setdefault("children", []).extend(self.entries("node", inside))
            elif shape == "question" and key == "options" or child.name == "option":
                out.setdefault("options", []).extend(self.entries("option", [child]))
            elif key in _LISTS.get(shape, ()):
                out.setdefault(key, []).extend(self.lines(child))
            elif key in ENTRIES[shape].values():
                out[key] = self.words_of(child)
            else:
                words += self.words_of(child)
        if words.strip():
            free = [key for key in _WORDS[shape] if key not in out]
            if free:
                out[free[0]] = words.strip()
        return out

    def lines(self, node: Element) -> list[str]:
        """The texts inside ``<pros>`` or a list: one for each element or line."""
        inner = [c for c in node.children if isinstance(c, Element)]
        if inner:
            return [text for c in inner if (text := self.words_of(c))]
        return texts(self.words_of(node))


def _holds_entries(shape: str, node: Element, named: str) -> bool:
    """Whether an element such as ``<items>`` only stands around the entries."""
    inner = [c for c in node.children if isinstance(c, Element)]
    if not inner or named in ENTRIES[shape].values():
        return False
    return node.name in (
        "items",
        "options",
        "fields",
        "events",
        "nodes",
        "columns",
        "list",
    ) or (node.kind in ("list", "stack"))


__all__ = ["Children", "entries", "entry", "is_template", "numbers", "texts"]
