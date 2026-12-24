"""The names models write for the components, props, entries and values of ``kt.ui``.

Component and prop names are compared by :func:`plain`: without case, ``-`` and ``_``. The
web page reads the same words from ``ktui/table.json`` (``scripts/kt_ui_table.py``).
"""

import re
from typing import Any

from kohakuterrarium.builtins.kt_ui.components import CHART_KINDS, COMPONENTS


def _words(table: dict[str, str]) -> dict[str, str]:
    """``{name: "word word"}`` turned round: each word with the name it stands for."""
    return {word: name for name, words in table.items() for word in words.split()}


# Component names, plus the parts below that are no component of their own.
TAGS = {
    **{name.replace("_", ""): name for name in COMPONENTS},
    **_words(
        {
            "text": "p span markdown md paragraph txt body small caption label",
            "heading": "h1 h2 h3 h4 h5 h6 title",
            "divider": "hr separator rule",
            "stack": (
                "div box container panel group column col vstack flex article main aside "
                "header footer nav figure center fieldset content row hstack buttons "
                "buttongroup actions toolbar if show when"
            ),
            "grid": "columns stats",
            "callout": (
                "note alert warning tip info success danger error admonition notice "
                "banner hint important caution"
            ),
            "badge": "tag chip pill",
            "stat": "metric kpi statistic",
            "image": "img picture",
            "gallery": "images carousel",
            "link": "a",
            "code": "pre codeblock",
            "quote": "blockquote",
            "diagram": "mermaid flowchart",
            "math": "latex formula equation katex tex",
            "accordion": "details collapse collapsible expander expandable",
            "steps": "stepper",
            "list": "ul ol bullets",
            "table": "datatable",
            "tree": "filetree",
            "kv": "keyvalue properties dl descriptionlist definitionlist",
            "compare": "comparison proscons",
            "progress": "progressbar",
            "slider": "range",
            "text_input": "input textarea textfield",
            "select": "dropdown",
            "radio": "radiogroup",
            "toggle": "switch",
            "number": "numberinput",
            "date": "datepicker",
            "rating": "stars",
            "timer": "countdown stopwatch",
            "copy": "clipboard",
            "tab": "tabitem tabpanel tabpane",
            "each": "for foreach repeat loop",
            "html": "svg canvas style script iframe",
        }
    ),
    **{f"{kind}chart": "chart" for kind in CHART_KINDS},
    "state": "state",
    "let": "let",
    "computed": "let",
    "ui": "ui",
}
# What a name says beyond its component.
TAG_PROPS: dict[str, dict[str, Any]] = {
    **{f"h{n}": {"level": min(n, 4)} for n in range(1, 7)},
    **{
        name: {"direction": "row", "wrap": True, "align": "center"}
        for name in ("row", "hstack", "buttons", "buttongroup", "actions", "toolbar")
    },
    **{
        name: {"tone": tone}
        for name, tone in {
            "note": "info",
            "info": "info",
            "tip": "tip",
            "hint": "tip",
            "success": "success",
            "warning": "warning",
            "caution": "warning",
            "important": "warning",
            "alert": "warning",
            "danger": "danger",
            "error": "danger",
        }.items()
    },
    **{f"{kind}chart": {"kind": kind} for kind in CHART_KINDS},
    "small": {"size": "sm", "muted": True},
    "caption": {"size": "sm", "muted": True},
    "ol": {"ordered": True},
    "stopwatch": {"mode": "stopwatch"},
    "textarea": {"multiline": True},
}
# Elements that write inside a line of Markdown, with what stands around their words.
INLINE = {
    "b": "**",
    "strong": "**",
    "i": "*",
    "em": "*",
    "del": "~~",
    "s": "~~",
    "kbd": "`",
    "u": "",
    "sup": "",
    "sub": "",
    "mark": "",
    "font": "",
    "abbr": "",
    "br": "\n",
}
# Elements that are an entry of the component around them.
PARTS = frozenset(
    "li item step event entry field pair option choice row tr td th cell thead tbody tfoot "
    "column col node file folder branch pro con pros cons advantage advantages disadvantage "
    "disadvantages verdict summary dt dd series dataset data bar slice point question answer "
    "explain explanation image img label name value detail description title date legend "
    "figcaption caption content columns rows".split()
)

# Props every component may be given under another name.
COMMON_PROPS_WORDS = _words({"visible": "showwhen showif vif condition when test show"})
PROPS: dict[str, dict[str, str]] = {
    name: _words(table)
    for name, table in {
        "stack": {"direction": "dir orientation flow", "gap": "spacing space"},
        "grid": {"columns": "cols col count", "gap": "spacing space"},
        "card": {
            "title": "heading header label name",
            "subtitle": "description caption",
            "tone": "accent color variant type status",
        },
        "section": {"title": "heading header label name"},
        "tab": {"label": "title name heading header"},
        "accordion": {
            "title": "label heading header summary name",
            "open": "defaultopen expanded",
        },
        "text": {"value": "text content", "muted": "secondary dim"},
        "heading": {"value": "text title content label", "level": "size"},
        "badge": {
            "value": "text label content name",
            "tone": "color variant type status",
        },
        "stat": {
            "label": "title name caption",
            "value": "text content number amount",
            "hint": "description note subtitle detail delta change help sub",
            "tone": "color variant type status",
            "trend": "data sparkline history",
        },
        "callout": {
            "value": "text content message description body",
            "title": "heading header label",
            "tone": "type variant color kind level status",
        },
        "quote": {
            "value": "text content",
            "cite": "author source by from attribution",
        },
        "steps": {"items": "steps data entries", "current": "active step"},
        "timeline": {"items": "events data entries steps"},
        "progress": {
            "value": "current now percent progress",
            "max": "total goal target",
            "label": "title name text",
            "tone": "color variant",
            "style": "variant kind type shape",
        },
        "tree": {"items": "nodes data children root", "open": "expanded defaultopen"},
        "kv": {"fields": "items data pairs entries rows values", "columns": "cols"},
        "list": {"items": "data entries values", "ordered": "numbered"},
        "table": {
            "columns": "headers header cols fields head",
            "rows": "data items body values",
            "src": "file path",
            "sortable": "sort",
            "filter": "filterable search searchable",
        },
        "image": {"src": "url path href file", "alt": "caption title label"},
        "code": {
            "value": "code text content source",
            "lang": "language syntax",
        },
        "chart": {
            "kind": "type variant",
            "labels": "categories xaxis axis xlabels",
            "series": "data datasets values",
            "title": "label name heading",
        },
        "diagram": {
            "source": "code value text content chart definition",
            "title": "label name caption",
        },
        "html": {"source": "code content value html", "title": "label name"},
        "math": {"value": "latex tex formula expr", "display": "block"},
        "link": {"href": "url to src link", "label": "text title value name"},
        "icon": {"name": "icon value type", "tone": "color", "label": "text title"},
        "gallery": {"items": "images data pictures", "columns": "cols"},
        "compare": {"items": "options data entries choices"},
        "copy": {
            "value": "text content code command",
            "label": "title name",
        },
        "timer": {
            "mode": "type kind",
            "seconds": "duration time value",
            "label": "title name",
            "autostart": "autoplay start running",
        },
        "quiz": {
            "question": "title text prompt q label",
            "options": "choices answers items",
            "answer": "correct correctanswer correctindex solution answerindex",
            "explain": "explanation reason why feedback",
            "questions": "quiz data",
        },
        "button": {
            "label": "text title value name",
            "style": "variant type kind tone",
            "send": "prompt say reply",
            "disabled": "isdisabled",
            "href": "url to link",
        },
        "form": {"submit": "submitlabel submittext button"},
        "each": {"items": "in of data list array", "as": "item var name let"},
    }.items()
}
_INPUT = _words(
    {
        "bind": "state name model key var id field",
        "label": "title text caption",
        "value": "default defaultvalue initial checked defaultchecked",
        "options": "choices items values data",
        "placeholder": "hint",
    }
)
for _name, _component in COMPONENTS.items():
    if _component.group == "input":
        PROPS[_name] = _INPUT
# Props that say something the reader should see, where a component has no such prop: above it
# or below it.
ABOVE = frozenset("title label heading caption name".split())
BELOW = frozenset("description subtitle footer note hint message detail".split())

# Props of HTML that say how something looks or reacts, which KT decides itself.
IGNORED = frozenset(
    "class classname style id key role ref slot width height minwidth maxwidth padding "
    "margin background backgroundcolor border borderradius shadow tabindex target rel "
    "align justify justifycontent alignitems flex size weight font gap spacing".split()
)
IGNORED_STARTS = ("on", "aria", "data-", "v-")

# Words for the values of an enum prop, by the prop.
_SIZE = {"xs": "sm", "small": "sm", "medium": "md", "large": "lg", "xl": "lg"}
VALUES: dict[str, dict[str, str]] = {
    "tone": _words(
        {
            "neutral": "default secondary gray grey muted subtle light dark none normal",
            "info": "primary blue note information notice accent brand cyan",
            "tip": "hint purple violet idea suggestion highlight",
            "success": "good green positive ok done safe completed",
            "warning": "warn caution yellow orange amber important attention",
            "danger": "error bad red negative critical destructive fail failed",
        }
    ),
    "gap": {**_SIZE, "0": "none", "2xl": "lg"},
    "size": {**_SIZE, "normal": "md", "base": "md"},
    "direction": _words({"row": "horizontal", "column": "vertical col"}),
    "align": _words(
        {
            "start": "left top flexstart",
            "end": "right bottom flexend",
            "center": "middle",
        }
    ),
    "layout": _words({"page": "wide full fullwidth large", "inline": "default normal"}),
    "mode": _words({"countdown": "timer pomodoro", "stopwatch": "countup"}),
    "kind": _words(
        {
            "bar": "column columns bars histogram horizontal",
            "pie": "donut doughnut",
            "stacked": "stackedbar stack",
            "line": "lines spline",
            "scatter": "points bubble",
            "gauge": "meter",
            "heatmap": "heat",
        }
    ),
    "style": _words(
        {
            "ring": "circle circular radial",
            "bar": "line linear",
            "primary": "default main solid filled",
            "secondary": "outline ghost text plain light neutral",
            "danger": "destructive warning error",
        }
    ),
    "name": _words(
        {
            "check": "checkmark tick done success ok",
            "close": "x cross no",
            "warning": "alert caution",
            "error": "danger fail",
            "help": "question",
            "heart": "love favorite",
            "time": "clock timer",
            "user": "person profile",
            "users": "people team group",
            "settings": "gear cog config",
            "search": "magnifier find",
            "link": "url external",
            "document": "file doc page",
            "chart": "graph stats analytics",
            "lightning": "bolt zap energy flash",
            "rocket": "launch",
            "idea": "lightbulb bulb tip",
            "lock": "security secure shield",
            "location": "map pin place",
            "email": "mail envelope",
            "chat": "message comment",
            "money": "dollar currency payment cost",
        }
    ),
    "status": _words(
        {
            "done": "completed complete finished success ok passed",
            "current": "active inprogress doing ongoing now started",
            "todo": "pending upcoming next planned open waiting",
        }
    ),
    "format": _words(
        {
            "text": "string",
            "number": "integer int float decimal numeric",
            "percent": "percentage pct",
            "currency": "money usd price",
            "date": "datetime",
        }
    ),
}
VALUES["icon"] = VALUES["name"]

# The keys of one entry of a list prop. ``label`` and ``value`` … are what the drawing reads.
_TITLED = {
    "title": "label name heading text event step what",
    "detail": "description desc body content details subtitle note summary",
}
_LABELLED = "name key title term field property attribute text"
ENTRIES: dict[str, dict[str, str]] = {
    name: _words(table)
    for name, table in {
        "field": {
            "label": _LABELLED,
            "value": "val content detail description data v definition",
        },
        "option": {"label": "text name title", "value": "id key val"},
        "column": {
            "key": "field id name prop accessor accessorkey dataindex datakey value",
            "label": "title header text headername",
            "align": "alignment textalign",
            "format": "type",
            "digits": "decimals precision",
        },
        "step": {**_TITLED, "status": "state"},
        "event": {**_TITLED, "date": "time year when period day", "tone": "color type"},
        "node": {
            "label": "name title text file key",
            "children": "items nodes files child",
            "badge": "tag note hint detail description",
            "open": "expanded",
        },
        "picture": {
            "src": "url path image href file",
            "caption": "title label text description",
        },
        "side": {
            "title": "name label option heading",
            "pros": "pro advantages strengths good plus",
            "cons": "con disadvantages weaknesses bad minus",
            "verdict": (
                "summary conclusion bestfor recommendation note description detail"
            ),
        },
        "series": {"name": "label title key", "data": "values value points y"},
        "question": {
            "question": "title text prompt q label",
            "options": "choices answers items",
            "answer": "correct correctanswer correctindex solution answerindex",
            "explain": "explanation reason why feedback",
        },
    }.items()
}
# Which entries each list prop holds.
LISTS = {
    "kv.fields": "field",
    "select.options": "option",
    "radio.options": "option",
    "quiz.options": "option",
    "quiz.questions": "question",
    "table.columns": "column",
    "steps.items": "step",
    "timeline.items": "event",
    "tree.items": "node",
    "gallery.items": "picture",
    "compare.items": "side",
    "chart.series": "series",
}


def plain(name: str) -> str:
    """``name`` as the tables here have it."""
    return re.split(r"[.:]", name)[-1].lower().replace("-", "").replace("_", "")


def short_name(tag: str) -> str:
    """The plain name of a tag; ``CardHeader`` and ``Card.Header`` are a ``header``."""
    short = plain(tag)
    if short in TAGS or short in PARTS or short in INLINE:
        return short
    for component in COMPONENTS:
        rest = short.removeprefix(component.replace("_", ""))
        if rest != short and (rest in TAGS or rest in PARTS):
            return rest
    return short


def kind_of(tag: str) -> str:
    """The component a tag stands for, or nothing."""
    return TAGS.get(short_name(tag), "")


def choice(prop: str, value: Any, choices: tuple[str, ...]) -> str | None:
    """The one of ``choices`` that ``value`` says for ``prop``, or nothing."""
    if value in choices:
        return value
    if not isinstance(value, str):
        return None
    short = plain(value.strip())
    for known in choices:
        if plain(known) == short:
            return known
    word = VALUES.get(prop, {}).get(short)
    return word if word in choices else None


def table() -> dict[str, Any]:
    """The components and the words for them as the web page reads them."""
    return {
        "components": {
            name: {
                "group": component.group,
                "props": {
                    key: {
                        "kind": prop.kind,
                        **({"required": True} if prop.required else {}),
                        **({"choices": list(prop.choices)} if prop.choices else {}),
                        **({"low": prop.low} if prop.low is not None else {}),
                        **({"high": prop.high} if prop.high is not None else {}),
                    }
                    for key, prop in component.props.items()
                },
            }
            for name, component in COMPONENTS.items()
        },
        "tags": TAGS,
        "tagProps": TAG_PROPS,
        "inline": INLINE,
        "parts": sorted(PARTS),
        "commonProps": COMMON_PROPS_WORDS,
        "props": PROPS,
        "above": sorted(ABOVE),
        "below": sorted(BELOW),
        "ignored": sorted(IGNORED),
        "ignoredStarts": list(IGNORED_STARTS),
        "values": VALUES,
        "entries": ENTRIES,
        "lists": LISTS,
    }


__all__ = [
    "ABOVE",
    "BELOW",
    "COMMON_PROPS_WORDS",
    "ENTRIES",
    "IGNORED",
    "IGNORED_STARTS",
    "INLINE",
    "LISTS",
    "PARTS",
    "PROPS",
    "TAGS",
    "TAG_PROPS",
    "VALUES",
    "choice",
    "kind_of",
    "plain",
    "short_name",
    "table",
]
