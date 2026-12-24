"""The ``kt.ui`` v1 component table: every node type and the kind of each prop.

The validator, the JSON schema and the text fallback all read this table, so
a component is defined once. Prop kinds:

``text``    string, may contain ``{{ expr }}``
``literal`` plain string, no templates
``expr``    a bare expression string (no braces)
``bool`` / ``num`` / ``int``  the value, or a ``{{ expr }}`` string
``enum``    one of the listed strings, or a ``{{ expr }}`` string that yields one
``var``     name of a ``state`` entry (``bind`` targets)
``name``    a message name (``send``)
``src``     image source: ``data:image/...`` or the path of an image file
``file``    path of a data file (CSV, TSV, JSON, JSON Lines)
``url``     an outward ``http(s)://`` link, or a ``{{ expr }}`` template
``list``    a JSON array, or a ``{{ expr }}`` string that yields one
``map``     a JSON object, or a ``{{ expr }}`` string that yields one
``setmap``  object of state name -> bare expression
``children`` / ``child`` / ``tabs``  nested nodes
"""

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Prop:
    """One prop of a component."""

    kind: str
    required: bool = False
    choices: tuple[str, ...] = ()
    low: float | None = None
    high: float | None = None


@dataclass(frozen=True)
class Component:
    """A node type: its props and whether it is an input or action."""

    props: dict[str, Prop] = field(default_factory=dict)
    group: str = "content"


_GAP = ("none", "sm", "md", "lg")
_TONE = ("neutral", "info", "tip", "success", "warning", "danger")
CHART_KINDS = (
    "bar",
    "stacked",
    "line",
    "area",
    "pie",
    "scatter",
    "radar",
    "heatmap",
    "gauge",
)
STEP_STATUS = ("done", "current", "todo")
ICONS = (
    "check",
    "close",
    "warning",
    "info",
    "error",
    "help",
    "star",
    "heart",
    "time",
    "calendar",
    "user",
    "users",
    "settings",
    "search",
    "link",
    "download",
    "upload",
    "document",
    "folder",
    "code",
    "chart",
    "lightning",
    "rocket",
    "idea",
    "lock",
    "flag",
    "location",
    "email",
    "chat",
    "money",
)
TIMER_MODES = ("countdown", "stopwatch")
COLUMN_FORMATS = ("text", "number", "percent", "currency", "date")
_INPUT = {"bind": Prop("var", required=True), "label": Prop("text")}

COMMON_PROPS: dict[str, Prop] = {
    "type": Prop("literal", required=True),
    "visible": Prop("bool"),
    "alt": Prop("text"),
}

COMPONENTS: dict[str, Component] = {
    # layout
    "stack": Component(
        {
            "direction": Prop("enum", choices=("column", "row")),
            "gap": Prop("enum", choices=_GAP),
            "wrap": Prop("bool"),
            "align": Prop("enum", choices=("start", "center", "end", "stretch")),
            "children": Prop("children", required=True),
        },
        "layout",
    ),
    "grid": Component(
        {
            "columns": Prop("int", low=1, high=12),
            "gap": Prop("enum", choices=_GAP),
            "children": Prop("children", required=True),
        },
        "layout",
    ),
    "card": Component(
        {
            "title": Prop("text"),
            "subtitle": Prop("text"),
            "icon": Prop("enum", choices=ICONS),
            "tone": Prop("enum", choices=_TONE),
            "children": Prop("children", required=True),
        },
        "layout",
    ),
    "section": Component(
        {"title": Prop("text"), "children": Prop("children", required=True)},
        "layout",
    ),
    "tabs": Component({"children": Prop("tabs", required=True)}, "layout"),
    "tab": Component(
        {"label": Prop("text", required=True), "children": Prop("children")},
        "layout",
    ),
    "divider": Component({}, "layout"),
    "accordion": Component(
        {
            "title": Prop("text", required=True),
            "open": Prop("bool"),
            "children": Prop("children", required=True),
            # YYYY-MM-DD, shown after the title in the reader's own form
            "date": Prop("text"),
        },
        "layout",
    ),
    # content
    "text": Component(
        {
            "value": Prop("text", required=True),
            "size": Prop("enum", choices=("sm", "md", "lg")),
            "muted": Prop("bool"),
        }
    ),
    "heading": Component(
        {"value": Prop("text", required=True), "level": Prop("int", low=1, high=4)}
    ),
    "badge": Component(
        {"value": Prop("text", required=True), "tone": Prop("enum", choices=_TONE)}
    ),
    "stat": Component(
        {
            "label": Prop("text"),
            "value": Prop("text", required=True),
            "hint": Prop("text"),
            "tone": Prop("enum", choices=_TONE),
            "trend": Prop("list"),
        }
    ),
    "callout": Component(
        {
            "value": Prop("text", required=True),
            "title": Prop("text"),
            "tone": Prop("enum", choices=_TONE),
        }
    ),
    "quote": Component({"value": Prop("text", required=True), "cite": Prop("text")}),
    "steps": Component({"items": Prop("list", required=True), "current": Prop("int")}),
    "timeline": Component({"items": Prop("list", required=True)}),
    "progress": Component(
        {
            "value": Prop("num", required=True),
            "max": Prop("num"),
            "label": Prop("text"),
            "tone": Prop("enum", choices=_TONE),
            "style": Prop("enum", choices=("bar", "ring")),
        }
    ),
    "tree": Component({"items": Prop("list", required=True), "open": Prop("bool")}),
    "kv": Component(
        {"fields": Prop("list", required=True), "columns": Prop("int", low=1, high=4)}
    ),
    "list": Component({"items": Prop("list", required=True), "ordered": Prop("bool")}),
    "table": Component(
        {
            "columns": Prop("list"),
            "rows": Prop("list"),
            "src": Prop("file"),
            "sortable": Prop("bool"),
            "filter": Prop("bool"),
        }
    ),
    "image": Component(
        {
            "src": Prop("src", required=True),
            "alt": Prop("text"),
            "width": Prop("int", low=16, high=2048),
        }
    ),
    "code": Component({"value": Prop("text", required=True), "lang": Prop("literal")}),
    # data
    "chart": Component(
        {
            "kind": Prop("enum", required=True, choices=CHART_KINDS),
            "labels": Prop("list"),
            "series": Prop("list"),
            "src": Prop("file"),
            "x": Prop("text"),
            "y": Prop("list"),
            "title": Prop("text"),
            "height": Prop("int", low=80, high=800),
            "min": Prop("num"),
            "max": Prop("num"),
        },
        "data",
    ),
    "diagram": Component(
        {"source": Prop("text", required=True), "title": Prop("text")}, "data"
    ),
    "html": Component(
        {
            "source": Prop("literal", required=True),
            "title": Prop("text"),
            "height": Prop("int", low=40, high=2000),
        },
        "data",
    ),
    "math": Component(
        {"value": Prop("literal", required=True), "display": Prop("bool")}, "data"
    ),
    # links, icons, media and comparisons
    "link": Component(
        {
            "href": Prop("url", required=True),
            "label": Prop("text"),
            "style": Prop("enum", choices=("link", "button")),
        }
    ),
    "icon": Component(
        {
            "name": Prop("enum", required=True, choices=ICONS),
            "label": Prop("text"),
            "size": Prop("enum", choices=("sm", "md", "lg")),
            "tone": Prop("enum", choices=_TONE),
        }
    ),
    "gallery": Component(
        {"items": Prop("list", required=True), "columns": Prop("int", low=1, high=6)}
    ),
    "compare": Component({"items": Prop("list", required=True)}),
    "copy": Component({"value": Prop("text", required=True), "label": Prop("text")}),
    "timer": Component(
        {
            "mode": Prop("enum", choices=TIMER_MODES),
            "seconds": Prop("num", low=0, high=604800),
            "label": Prop("text"),
            "autostart": Prop("bool"),
        }
    ),
    "quiz": Component(
        {
            "question": Prop("text", required=True),
            "options": Prop("list", required=True),
            "answer": Prop("literal", required=True),
            "explain": Prop("text"),
        }
    ),
    # inputs
    "number": Component(
        {**_INPUT, "min": Prop("num"), "max": Prop("num"), "step": Prop("num")},
        "input",
    ),
    "slider": Component(
        {
            **_INPUT,
            "min": Prop("num", required=True),
            "max": Prop("num", required=True),
            "step": Prop("num"),
        },
        "input",
    ),
    "text_input": Component(
        {**_INPUT, "placeholder": Prop("text"), "multiline": Prop("bool")}, "input"
    ),
    "select": Component({**_INPUT, "options": Prop("list", required=True)}, "input"),
    "radio": Component({**_INPUT, "options": Prop("list", required=True)}, "input"),
    "toggle": Component(dict(_INPUT), "input"),
    "checkbox": Component(dict(_INPUT), "input"),
    "date": Component(dict(_INPUT), "input"),
    "rating": Component({**_INPUT, "max": Prop("int", low=3, high=10)}, "input"),
    # actions
    "button": Component(
        {
            "label": Prop("text", required=True),
            "style": Prop("enum", choices=("primary", "secondary", "danger")),
            "set": Prop("setmap"),
            "send": Prop("name"),
            "message": Prop("text"),
            "data": Prop("map"),
            "disabled": Prop("bool"),
        },
        "action",
    ),
    "form": Component(
        {
            "children": Prop("children", required=True),
            "send": Prop("name"),
            "message": Prop("text"),
            "submit": Prop("text"),
            "data": Prop("map"),
        },
        "action",
    ),
    # repeat
    "each": Component(
        {
            "items": Prop("expr", required=True),
            "as": Prop("literal"),
            "child": Prop("child", required=True),
        },
        "repeat",
    ),
}

# The node drawn for a component that cannot be: ``what`` it is and ``why``.
LEFT_OUT = "left_out"
INPUT_TYPES = frozenset(t for t, c in COMPONENTS.items() if c.group == "input")

__all__ = [
    "CHART_KINDS",
    "COLUMN_FORMATS",
    "COMMON_PROPS",
    "COMPONENTS",
    "Component",
    "ICONS",
    "INPUT_TYPES",
    "LEFT_OUT",
    "Prop",
    "STEP_STATUS",
    "TIMER_MODES",
]
