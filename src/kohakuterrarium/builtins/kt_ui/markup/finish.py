"""What single components need before they can be drawn: a quiz its answer, a table its
columns, a chart its series, and the shapes in which models give them.

:func:`finish` gives the spec nodes for one component, or ``None`` when nothing of it can be
drawn. ``ktui/markup/finish.js`` in the frontend does the same.
"""

from collections.abc import Callable
from typing import TYPE_CHECKING, Any

from kohakuterrarium.builtins.kt_ui.components import COMPONENTS, INPUT_TYPES, Prop
from kohakuterrarium.builtins.kt_ui.markup.entries import (
    Children,
    entries,
    entry,
    is_template,
    numbers,
)
from kohakuterrarium.builtins.kt_ui.markup.inline import (
    clean,
    decode,
    markdown,
    text_node,
)
from kohakuterrarium.builtins.kt_ui.markup.lex import Attr, Element
from kohakuterrarium.builtins.kt_ui.markup.values import (
    Unread,
    Values,
    constant,
    display,
    number_of,
    read_expr,
)
from kohakuterrarium.builtins.kt_ui.markup.words import LISTS, PROPS, plain
from kohakuterrarium.builtins.kt_ui.shapes import (
    MAX_COMPARE_ITEMS,
    MAX_GALLERY_ITEMS,
    is_outward_url,
)
from kohakuterrarium.builtins.kt_ui.spec import valid_name

if TYPE_CHECKING:
    from kohakuterrarium.builtins.kt_ui.markup.convert import Block

# Attributes that are no prop but that a component can still use.
EXTRA: dict[str, frozenset[str]] = {
    **{kind: frozenset({"value"}) for kind in INPUT_TYPES},
    "button": frozenset({"href"}),
    "tabs": frozenset({"items"}),
    "accordion": frozenset({"items"}),
    "timer": frozenset({"minutes", "hours"}),
    "quiz": frozenset({"questions"}),
    "card": frozenset({"footer"}),
}
DRAWN = "drawn"
_LETTERS = "abcdefgh"
_MARKS = ("**", "`", "](")
_ROWS = ("tr", "row")
_CELLS = ("td", "th", "cell")
_DATA_WORDS = frozenset({"data", "value", "values", "points", "y"})


def _lines(items: list[str], ordered: bool) -> str:
    marks = [f"{i + 1}. " if ordered else "- " for i in range(len(items))]
    return "\n".join(mark + item for mark, item in zip(marks, items))


def _constant(attr: Attr | None, values: Values) -> Any:
    """What an attribute holds, before any prop has a say: a constant, or ``None``."""
    if attr is None or attr.kind == "bare":
        return None
    text = attr.value.strip()
    if attr.kind == "str" and not text.startswith(("[", "{")):
        return values.template(decode(attr.value))
    try:
        return values.fill(constant(read_expr(text)))
    except Unread:
        return None


def _read(values: Values, name: str, prop: Prop, attr: Attr) -> Any:
    """The value of ``attr``, or ``None`` when it says none."""
    try:
        return values.read(name, prop, attr)
    except Unread:
        return None


# -- content ----------------------------------------------------------------------------------


def _needs_value(block: "Block", node: Element, out: dict, rest: dict, values: Values):
    return [out] if out.get("value") else []


def _stat(block: "Block", node: Element, out: dict, rest: dict, values: Values):
    if not out.get("value"):
        for key in ("hint", "label"):
            if out.get(key):
                out["value"] = out.pop(key)
                break
    return [out] if out.get("value") else []


def _callout(block: "Block", node: Element, out: dict, rest: dict, values: Values):
    if not out.get("value") and out.get("title"):
        out["value"] = out.pop("title")
    return [out] if out.get("value") else []


def _icon(block: "Block", node: Element, out: dict, rest: dict, values: Values):
    if "name" in out:
        return [out]
    said = " ".join(
        part
        for part in (rest["emoji"].value if "emoji" in rest else "", out.get("label"))
        if part
    )
    return [text_node(said)] if said else []


def _image(block: "Block", node: Element, out: dict, rest: dict, values: Values):
    src = out.get("src")
    if not src:
        return None
    if is_outward_url(src):
        block.tell("<image>: a picture is a file; one on the web is only linked")
        return [{"type": "link", "href": src, "label": out.get("alt") or src}]
    return [out]


def _link(block: "Block", node: Element, out: dict, rest: dict, values: Values):
    href = out.get("href", "")
    if is_outward_url(href) or href.lower().startswith(("http://", "https://", "{{")):
        return [out]
    label = out.get("label", "")
    if href:
        block.tell(f"<link>: {href!r} is no http(s) address")
    said = f"{label} ({href})" if label and href else label or href
    return [text_node(said)] if said else None


def _gallery(block: "Block", node: Element, out: dict, rest: dict, values: Values):
    items = out.get("items")
    if not isinstance(items, list):
        return [out] if items else None
    kept, linked = [], []
    for item in items:
        src = item.get("src") if isinstance(item, dict) else item
        if not isinstance(src, str) or not src:
            continue
        caption = (
            (item.get("caption") or item.get("alt")) if isinstance(item, dict) else ""
        )
        if is_outward_url(src):
            linked.append({"type": "link", "href": src, "label": caption or src})
        else:
            kept.append(item)
    if linked:
        block.tell("<gallery>: a picture is a file; one on the web is only linked")
    if not kept and not linked:
        return None
    return [*_chunks(out, "items", kept, MAX_GALLERY_ITEMS), *linked]


def _chunks(out: dict, key: str, items: list, size: int) -> list[dict]:
    return [{**out, key: items[i : i + size]} for i in range(0, len(items), size)]


def _compare(block: "Block", node: Element, out: dict, rest: dict, values: Values):
    items = out.get("items")
    if not isinstance(items, list):
        return [out] if items else None
    return _chunks(out, "items", items, MAX_COMPARE_ITEMS) or None


def _list(block: "Block", node: Element, out: dict, rest: dict, values: Values):
    items = out.get("items")
    if isinstance(items, dict):
        items = [f"{key}: {display(value)}" for key, value in items.items()]
    if isinstance(items, list):
        items = [_said(item) for item in items]
        texts = [item for item in items if isinstance(item, str)]
        if any(mark in text for text in texts for mark in _MARKS):
            return [
                text_node(_lines(list(map(display, items)), out.get("ordered") is True))
            ]
    if not items:
        return None
    out["items"] = items
    return [out]


def _said(item: Any) -> Any:
    """An entry of a plain list as text."""
    if isinstance(item, list):
        return display(item)
    if not isinstance(item, dict):
        return item
    field = entry("step", item)
    if isinstance(field, dict) and field.get("title") and len(item) <= 2:
        detail = field.get("detail")
        return f"{field['title']}: {detail}" if detail else field["title"]
    return ", ".join(f"{key}: {display(value)}" for key, value in item.items())


def _entries(block: "Block", node: Element, out: dict, rest: dict, values: Values):
    """A component that only needs its list."""
    key = next(k for k, p in COMPONENTS[out["type"]].props.items() if p.kind == "list")
    return [out] if out.get(key) else None


# -- tables and charts ------------------------------------------------------------------------


def _table(block: "Block", node: Element, out: dict, rest: dict, values: Values):
    if "src" in out:
        return [out]
    columns, rows = out.get("columns"), out.get("rows")
    if isinstance(rows, dict):
        rows = [
            (
                {"": key, **row}
                if isinstance(row, dict)
                else [key, *(row if isinstance(row, list) else [row])]
            )
            for key, row in rows.items()
        ]
    if not columns and not rows:
        return None
    if rows is None:
        block.tell("<table>: it has no rows")
        rows = []
    if isinstance(rows, list):
        rows = [_row(row) for row in rows]
        if not columns:
            columns = _columns_of(rows)
        elif isinstance(columns, list):
            _match_keys(columns, rows)
    out["columns"], out["rows"] = columns or [], rows
    return [out]


def _row(row: Any) -> Any:
    if isinstance(row, str) and "|" in row:
        return [cell.strip() for cell in row.strip().strip("|").split("|")]
    if isinstance(row, dict):
        cells = next(
            (row[k] for k in ("cells", "values") if isinstance(row.get(k), list)), None
        )
        if cells is not None and len(row) == 1:
            return _row(cells)
        return {key: _cell(value) for key, value in row.items()}
    return [_cell(value) for value in row] if isinstance(row, list) else row


def _cell(value: Any) -> Any:
    if isinstance(value, dict):
        return ", ".join(f"{key}: {display(v)}" for key, v in value.items())
    return display(value) if isinstance(value, list) else value


def _columns_of(rows: list) -> list:
    keys: dict[str, None] = {}
    width = 0
    for row in rows:
        if isinstance(row, dict):
            keys.update(dict.fromkeys(row))
        width = max(width, len(row) if isinstance(row, list) else 1)
    if keys:
        return list(keys)
    return [{"key": f"column{i + 1}", "label": " "} for i in range(width)]


def _match_keys(columns: list, rows: list) -> None:
    """Finds the key of a column in its rows when it is written another way there."""
    found: dict[str, None] = {}
    for row in rows:
        if isinstance(row, dict):
            found.update(dict.fromkeys(row))
    if not found:
        return
    keys = [c.get("key") if isinstance(c, dict) else c for c in columns]
    free = [key for key in found if key not in keys]
    by_plain = {plain(key).replace(" ", ""): key for key in free}
    unmet = [
        i for i, key in enumerate(keys) if not isinstance(key, str) or key not in found
    ]
    by_place = len(unmet) == len(keys) == len(found)
    for i in unmet:
        column = (
            columns[i] if isinstance(columns[i], dict) else {"label": str(columns[i])}
        )
        names = (column.get("key"), column.get("label"))
        known = next(
            (
                by_plain[short]
                for name in names
                if isinstance(name, str)
                and (short := plain(name).replace(" ", "")) in by_plain
            ),
            free[i] if by_place else None,
        )
        if known is not None:
            columns[i] = {
                **column,
                "key": known,
                "label": column.get("label") or str(keys[i]),
            }


def _chart(block: "Block", node: Element, out: dict, rest: dict, values: Values):
    if "kind" not in out:
        words = PROPS["chart"]
        asked = any(
            words.get(plain(a.name), plain(a.name)) == "kind" for a in node.attrs
        )
        out["kind"] = "" if asked else "bar"
    if "src" not in out:
        labels, series = out.get("labels"), out.get("series")
        if series is not None and not is_template(series):
            labels, series = _series(out, labels, series)
        if not series:
            return None
        if isinstance(labels, dict):
            labels = list(labels.values())
        if labels is not None:
            out["labels"] = labels
        out["series"] = series
        if not out["kind"] and not _is_computed(series):
            return [_as_table(out)]
    out["kind"] = out["kind"] or "bar"
    return [out]


def _series(out: dict, labels: Any, series: Any) -> tuple[Any, Any]:
    """Labels and series from the shapes other chart libraries take."""
    if isinstance(series, dict):
        if series and all(not isinstance(v, (list, dict)) for v in series.values()):
            return list(series), [{"name": "", "data": numbers(list(series.values()))}]
        if "datasets" in series:
            return series.get("labels", labels), entries("series", series["datasets"])
    points = (
        isinstance(series, list) and series and all(isinstance(v, dict) for v in series)
    )
    if points:
        known = [entry("series", dict(v)) for v in series]
        single = not any(map(_is_series, series, known))
        named = all(
            len(item) == 2 and "name" in made for item, made in zip(series, known)
        )
        if single and named and out["kind"] != "gauge":
            data = [_point(made["data"]) for made in known]
            if all(any(map(_is_data, v)) for v in series):
                return [made["name"] for made in known], [{"name": "", "data": data}]
        if single and not any(_is_data(k) for v in series for k in v):
            return _from_rows(series, out.get("x"))
    return labels, entries("series", series)


def _is_data(key: str) -> bool:
    return plain(key) in _DATA_WORDS


def _is_computed(series: Any) -> bool:
    """Whether the length of the data is only known when it is drawn."""
    return is_template(series) or any(
        is_template(one.get("data")) for one in series if isinstance(one, dict)
    )


def _point(data: Any) -> Any:
    """The one value of a series that is a point."""
    if is_template(data):
        return data
    return data[0] if data else None


def _is_series(item: dict, made: dict) -> bool:
    """Whether ``item``, read as ``made``, holds several values and not one point."""
    if any(isinstance(value, (list, dict)) for value in item.values()):
        return True
    if is_template(made["data"]):
        return any(plain(key) in ("data", "values", "points") for key in item)
    return len(made["data"]) > 1


def _from_rows(rows: list[dict], x: Any) -> tuple[list, list]:
    """``[{month: "Jan", sales: 3}]``: a label and a number for each series in every row."""
    keys = list(dict.fromkeys(key for row in rows for key in row))
    if not keys:
        return [], []
    first = (
        x
        if x in keys
        else next(
            (k for k in keys if any(isinstance(row.get(k), str) for row in rows)),
            keys[0],
        )
    )
    labels = [row.get(first) for row in rows]
    return labels, [
        {"name": key, "data": numbers([row.get(key) for row in rows])}
        for key in keys
        if key != first
    ]


def _as_table(out: dict) -> dict[str, Any]:
    """The data of a chart nobody can draw."""
    series = (
        [s for s in out["series"] if isinstance(s, dict)]
        if isinstance(out["series"], list)
        else []
    )
    labels = out.get("labels") if isinstance(out.get("labels"), list) else []
    size = max(
        [
            len(labels),
            *(len(s["data"]) for s in series if isinstance(s.get("data"), list)),
        ]
    )
    columns = [{"key": "label", "label": " "}] + [
        {"key": f"s{i}", "label": display(s.get("name") or " ")}
        for i, s in enumerate(series)
    ]
    rows = [
        [labels[i] if i < len(labels) and labels[i] is not None else ""]
        + [
            (
                s["data"][i]
                if isinstance(s.get("data"), list) and i < len(s["data"])
                else ""
            )
            for s in series
        ]
        for i in range(size)
    ]
    return {"type": "table", "columns": columns, "rows": rows}


# -- quizzes ----------------------------------------------------------------------------------


def quiz_children(block: "Block", children: list, out: dict, values: Values) -> list:
    """Takes the options and the questions out of what is inside a quiz."""
    reader = _children(block, values)
    kept, options = [], []
    for child in children:
        name = child.name if isinstance(child, Element) else ""
        if name in ("option", "choice", "li", "item"):
            options += (made := reader.entries("option", [child])[-1:])
            if made and any(
                plain(a.name) in ("correct", "answer", "iscorrect")
                and a.value != "false"
                for a in child.attrs
            ):
                option = options.pop()
                said = {k: option[k] for k in ("value", "label") if k in option}
                if said:
                    out["answer"] = display(next(iter(said.values())))
                    options.append(said)
        elif name in ("options", "choices", "list", "ul", "ol"):
            quiz_children(block, child.children, out, values)
        elif name == "question" and any(isinstance(c, Element) for c in child.children):
            inner: dict[str, Any] = {}
            left = quiz_children(block, child.children, inner, values)
            inner |= {
                k: v
                for k, v in reader.entry(
                    "question", Element("", "", 0, child.attrs, left)
                ).items()
                if k not in inner
            }
            out.setdefault("questions", []).append(inner)
        else:
            kept.append(child)
    if options:
        out["options"] = options
    return kept


def _quiz(block: "Block", node: Element, out: dict, rest: dict, values: Values):
    several = out.pop("questions", None) or _constant(rest.get("questions"), values)
    if several:
        title = out.get("question")
        drawn = [{"type": "heading", "level": 3, "value": title}] if title else []
        for item in entries("question", several):
            drawn += _one_quiz(block, {"type": "quiz", **item})
        return drawn
    number = next(
        (
            a
            for a in node.attrs
            if PROPS["quiz"].get(plain(a.name), plain(a.name)) == "answer"
        ),
        None,
    )
    if (
        number is not None
        and number.kind == "expr"
        and (found := number_of(number.value)) is not None
    ):
        out["answer"] = found
    return _one_quiz(block, out)


def _one_quiz(block: "Block", out: dict) -> list[dict[str, Any]]:
    options = (
        entries("option", out["options"])
        if "options" in out and not is_template(out["options"])
        else out.get("options")
    )
    question = display(out.get("question", ""))
    made = {"type": "quiz", "question": question, "options": options}
    if "visible" in out:
        made["visible"] = out["visible"]
    if out.get("explain"):
        made["explain"] = display(out["explain"])
    if isinstance(options, list) and options and question:
        answer = _answer(options, out.get("answer"))
        if answer is not None:
            return [{**made, "answer": answer}]
        block.tell(
            f"<quiz>: its answer {display(out.get('answer', ''))!r} is none of its options"
        )
    elif is_template(options) and isinstance(out.get("answer"), str):
        return [{**made, "answer": out["answer"]}]
    else:
        block.tell("<quiz>: it needs a question, options and an answer")
    labels = (
        [
            display(o.get("label", o["value"]) if isinstance(o, dict) else o)
            for o in options or []
        ]
        if isinstance(options, list)
        else []
    )
    said = [question, _lines(labels, False), made.get("explain", "")]
    return [text_node("\n\n".join(filter(None, said)))]


def _answer(options: list, answer: Any) -> str | None:
    """The value of the option that ``answer`` means: its value, label, letter or index."""
    if isinstance(answer, list):
        answer = answer[0] if len(answer) == 1 else None
    if answer is None:
        return None
    values = [display(o.get("value") if isinstance(o, dict) else o) for o in options]
    labels = [
        display(o.get("label", o.get("value")) if isinstance(o, dict) else o)
        for o in options
    ]
    if isinstance(answer, (int, float)) and not isinstance(answer, bool):
        shown = display(answer)
        if shown in values:
            return shown
        return values[int(answer)] if 0 <= answer < len(values) else None
    said = display(answer).strip()
    for known in (values, labels):
        for value, text in zip(values, known):
            if text.strip().lower() == said.lower():
                return value
    short = said.lower().rstrip(".)")
    if len(short) == 1 and short in _LETTERS and _LETTERS.index(short) < len(values):
        return values[_LETTERS.index(short)]
    tails = [
        v
        for v, t in zip(values, labels)
        if t.lower().endswith(said.lower()) and len(said) > 1
    ]
    return tails[0] if len(tails) == 1 else None


# -- layout, inputs and actions ---------------------------------------------------------------


def tabs_in(children: list[dict]) -> list[dict]:
    """``children`` with the tabs that stand among them in a ``tabs`` of their own."""
    out: list[dict] = []
    for child in children:
        if child.get("type") != "tab":
            out.append(child)
        elif out and out[-1].get("type") == "tabs" and out[-1].get("loose"):
            out[-1]["children"].append(child)
        else:
            out.append({"type": "tabs", "loose": True, "children": [child]})
    for child in out:
        child.pop("loose", None)
    return out


def _panels(
    block: "Block", rest: dict, values: Values, kind: str, key: str
) -> list[dict]:
    """``items={[{title, content}]}`` of tabs and accordions as nodes."""
    found = []
    items = _constant(rest.get("items"), values)
    for item in items if isinstance(items, list) else []:
        if not isinstance(item, dict):
            continue
        names = PROPS[kind]
        label = next(
            (item[k] for k in item if names.get(plain(k), plain(k)) == key), None
        )
        words = [
            v for k, v in item.items() if v is not label and isinstance(v, (str, list))
        ]
        if label is None or not words:
            continue
        inside = [
            (
                {"type": "list", "items": [display(e) for e in v]}
                if isinstance(v, list)
                else text_node(v)
            )
            for v in words
        ]
        found.append({"type": kind, key: display(label), "children": inside})
    return found


def _tabs(block: "Block", node: Element, out: dict, rest: dict, values: Values):
    children = [*out.get("children", []), *_panels(block, rest, values, "tab", "label")]
    if not any(child.get("type") == "tab" for child in children):
        return [{**out, "type": "stack", "children": children}] if children else None
    tabs: list[dict] = []
    for child in children:
        if child.get("type") == "tab":
            tabs.append(child)
        elif tabs:
            tabs[-1].setdefault("children", []).append(child)
        else:
            tabs.append({"type": "tab", "label": "…", "children": [child]})
    return [{**out, "children": tabs}]


def _tab(block: "Block", node: Element, out: dict, rest: dict, values: Values):
    out.setdefault("label", "…")
    return _container(block, node, out, rest, values)


def _container(block: "Block", node: Element, out: dict, rest: dict, values: Values):
    out["children"] = tabs_in(out.get("children", []))
    return [out]


def _card(block: "Block", node: Element, out: dict, rest: dict, values: Values):
    _container(block, node, out, rest, values)
    if "emoji" in rest:
        out["title"] = f"{rest['emoji'].value} {out.get('title', '')}".strip()
    if footer := display(_constant(rest.get("footer"), values)):
        out["children"].append(
            {"type": "text", "value": footer, "size": "sm", "muted": True}
        )
    return [out]


def _accordion(block: "Block", node: Element, out: dict, rest: dict, values: Values):
    if panels := _panels(block, rest, values, "accordion", "title"):
        return [*panels, *tabs_in(out.get("children", []))]
    _container(block, node, out, rest, values)
    if "title" in out:
        return [out]
    out.pop("open", None)
    inside = out["children"]
    if all(child.get("type") == "accordion" for child in inside):
        return inside
    return [{**out, "type": "section"}]


def _each(block: "Block", node: Element, out: dict, rest: dict, values: Values):
    if "as" in out and not valid_name(out["as"]):
        out.pop("as")
    return [out] if "items" in out and "child" in out else None


def _input(block: "Block", node: Element, out: dict, rest: dict, values: Values):
    kind = out["type"]
    if kind == "slider":
        out.setdefault("min", 0)
        out.setdefault("max", 100)
    if kind in ("select", "radio") and not out.get("options"):
        return None
    block.bound(node, out, rest)
    return [out]


def _button(block: "Block", node: Element, out: dict, rest: dict, values: Values):
    if "href" in rest:
        return _link(
            block,
            node,
            {
                "type": "link",
                "href": _read(
                    values, "href", COMPONENTS["link"].props["href"], rest["href"]
                )
                or "",
                "label": out.get("label", ""),
                "style": "button",
            },
            rest,
            values,
        )
    if (
        any(plain(a.name) == "send" and a.kind == "bare" for a in node.attrs)
        and "label" in out
    ):
        out["message"] = out["label"]
    out.setdefault("label", out.get("message", ""))
    return [out] if out["label"] else []


def _form(block: "Block", node: Element, out: dict, rest: dict, values: Values):
    children = tabs_in(out.get("children", []))
    if "message" not in out:
        # a form that is sent by the button inside it
        for child in reversed(children):
            if child.get("type") == "button" and "set" not in child:
                children.remove(child)
                out.setdefault("submit", child["label"])
                if "message" in child:
                    out["message"] = child["message"]
                break
    out["children"] = children
    if "message" not in out:
        out["message"] = "\n".join(
            f"{label or name}: {{{{ {name} }}}}" for name, label in _bound(children)
        ) or display(out.get("submit", "OK"))
    return [out]


def _bound(children: list[dict]) -> list[tuple[str, str]]:
    found = []
    for child in children:
        if child.get("type") in INPUT_TYPES:
            found.append((child["bind"], child.get("label", "")))
        found += _bound(child.get("children") or [])
    return found


def _timer(block: "Block", node: Element, out: dict, rest: dict, values: Values):
    for name, factor in (("minutes", 60), ("hours", 3600)):
        found = _constant(rest.get(name), values)
        found = number_of(found) if isinstance(found, str) else found
        if type(found) in (int, float) and "seconds" not in out:
            out["seconds"] = min(found * factor, 604800)
    if out.get("mode", "countdown") == "countdown" and "seconds" not in out:
        return None
    return [out]


_FINISH: dict[str, Callable] = {
    **{kind: _input for kind in INPUT_TYPES},
    **{kind: _entries for kind in ("steps", "timeline", "tree", "kv")},
    **{
        kind: _needs_value
        for kind in ("text", "heading", "badge", "quote", "code", "copy")
    },
    **{kind: _container for kind in ("stack", "grid", "section")},
    "accordion": _accordion,
    "button": _button,
    "callout": _callout,
    "card": _card,
    "chart": _chart,
    "compare": _compare,
    "each": _each,
    "form": _form,
    "gallery": _gallery,
    "icon": _icon,
    "image": _image,
    "link": _link,
    "list": _list,
    "quiz": _quiz,
    "stat": _stat,
    "tab": _tab,
    "table": _table,
    "tabs": _tabs,
    "timer": _timer,
}


def finish(
    block: "Block", node: Element, out: dict, rest: dict[str, Attr], values: Values
) -> list[dict[str, Any]] | None:
    """The nodes that draw one component, or ``None`` when it cannot be drawn."""
    kind = out["type"]
    if "hidden" in rest and "visible" not in out:
        hidden = _read(
            values, "visible", COMPONENTS["tree"].props["open"], rest["hidden"]
        )
        if isinstance(hidden, str):
            out["visible"] = "{{ not (" + hidden.strip()[2:-2].strip() + ") }}"
        elif hidden is not None:
            out["visible"] = not hidden
    if DRAWN in out:
        return out[DRAWN]
    for name in COMPONENTS[kind].props:
        shape = LISTS.get(f"{kind}.{name}")
        plain_value = name in out and not is_template(out[name])
        if shape and plain_value and shape not in ("series", "question"):
            out[name] = entries(shape, out[name])
    made = _FINISH[kind](block, node, out, rest, values) if kind in _FINISH else [out]
    if made is None:
        return None
    for one in made:
        known = COMPONENTS.get(one["type"])
        if known and any(
            p.required and k not in one for k, p in known.props.items() if k != "type"
        ):
            return None
    return made


# -- entries inside a component ---------------------------------------------------------------


def _children(block: "Block", values: Values) -> Children:
    def value_of(attr: Attr) -> Any:
        if attr.kind == "bare":
            return True
        if attr.kind == "str":
            return values.template(decode(attr.value))
        try:
            found = values.expr(attr.value)
            if found.names:
                return "{{ " + found.source + " }}"
            return values.fill(constant(found))
        except Unread as error:
            block.tell(str(error))
            return None

    return Children(value_of, lambda node: block.words_of(node, values))


def list_children(
    block: "Block", node: Element, children: list, out: dict, values: Values
) -> list[dict[str, Any]]:
    """Reads what stands inside a component that takes a list; gives what is left over."""
    kind = node.kind
    inner = [c for c in children if isinstance(c, Element)]
    key = {"table": "rows", "chart": "series"}.get(kind) or next(
        k for k, p in COMPONENTS[kind].props.items() if p.kind == "list"
    )
    if key in out:
        return block.nodes(children, values)
    if not inner and kind in ("list", "table"):
        words = values.template(clean(markdown("".join(c.text for c in children))))
        out[DRAWN] = [text_node(words)] if words else []
    elif kind == "list":
        drawn = block.bullets(
            inner, values, node.name == "ol" or out.get("ordered") is True
        )
        out[DRAWN] = (
            [{**out, **drawn[0]}] if drawn and drawn[0]["type"] == "list" else drawn
        )
    elif kind == "table":
        _table_children(block, inner, out, values)
    elif kind == "chart" and not inner:
        block.tell("<chart>: its data belongs into labels={[…]} and series={[…]}")
    else:
        shape = LISTS[f"{kind}.{key}"]
        out[key] = _children(block, values).entries(shape, children)
    return []


def _table_children(
    block: "Block", inner: list[Element], out: dict, values: Values
) -> None:
    reader = _children(block, values)
    rows: list = []
    columns: list = []

    def walk(node: Element, head: bool) -> None:
        cells = [
            c for c in node.children if isinstance(c, Element) and c.name in _CELLS
        ]
        if node.name in ("column", "col") and (node.attrs or node.children):
            columns.extend(reader.entries("column", [node]))
        elif node.name in _ROWS and not cells:
            rows.append(
                {a.name: reader.value_of(a) for a in node.attrs}
                or [block.words_of(node, values)]
            )
        elif cells:
            made = [block.words_of(cell, values) for cell in cells]
            titles = head or all(cell.name == "th" for cell in cells)
            if titles and not columns:
                columns.extend(_titles(made))
            else:
                rows.append([_number(cell) for cell in made])
        else:
            for child in node.children:
                if isinstance(child, Element):
                    walk(child, head or node.name == "thead")

    for node in inner:
        walk(node, node.name == "thead")
    if columns and "columns" not in out:
        out["columns"] = columns
    out["rows"] = rows


def _titles(names: list[str]) -> list:
    if len(set(names)) == len(names) and all(names):
        return list(names)
    return [
        {"key": f"column{i + 1}", "label": name or " "} for i, name in enumerate(names)
    ]


def _number(text: str) -> Any:
    """A cell that is nothing but a number, so that a column of them sorts as numbers."""
    plain_number = text.replace(".", "", 1).removeprefix("-").isdecimal()
    return number_of(text) if plain_number and not text.startswith("0") else text


__all__ = ["DRAWN", "EXTRA", "finish", "list_children", "quiz_children", "tabs_in"]
