"""The inline-UI part of ``## Presenting your answer`` (``ui.declarative``).

The component list is generated from ``kt_ui/components.py`` so the prompt
cannot drift from what the validator accepts.
"""

from kohakuterrarium.builtins.kt_ui.components import COMPONENTS, ICONS, Prop
from kohakuterrarium.builtins.kt_ui.markup.lex import RAW_CHILD, TEXT_CHILD

TONES = COMPONENTS["badge"].props["tone"].choices
_INTRO = """### Inline components

You write UI components directly in your reply, and the user sees them drawn. Where you would write a Markdown table, bullets that compare, a list of states or a row of numbers, write the component: it is read at a glance, and can be sorted, filtered and clicked.
- options or versions to choose from → `compare` where they have trade-offs, `table` where they share properties; a `button send="…"` for each one, and for a next step the user can pick: a click sends that text as their next message
- numbers from a measurement: before and after, by size, over time → `chart`{chart}; exact values or words by row → `table`; the one figure asked for → `stat`, with `trend` when its course matters; a level against a limit → `chart kind="gauge"`
- how parts work together, a flow, a sequence → `diagram` (Mermaid source), in place of ASCII art or a Mermaid code block
- where a task stands, a procedure → `steps`; a history or schedule → `timeline`; how far → `progress`
- what you changed or checked, by file or by part → `table`, a row each; file trees → `tree`; facts by name → `kv`
- what must not be missed before acting → `callout`; what proves the answer instead of being it → `accordion`; several views of one thing → `tabs`
- what-if values → `slider` or `number` with `let` values
- formulas → `math` (LaTeX); a cited passage → `quote`; a source → `link`; a command to paste → `copy`; image sets → `gallery`
- practice → `quiz`; a time box → `timer`; a score the user gives → `rating`{html}
Prose around it gives the answer first, then what a component cannot show: reasons, doubts, what comes next. Each component answers a question the user has, and each fact stands once, in the component or in the prose. Headings name the thing, and a tone says a state. One reply can hold several `<ui>` blocks."""
# What only a page does.
_CHART_PART = " (the user can switch it to a table of its values)"
_HTML_LINE = "\n- a custom visual the components cannot express, such as an SVG drawing or a one-off control → `html` (a sandboxed frame with no network: inline every script, style and image)"

_SYNTAX = """#### Writing a block
- `<ui>` at the start of a line opens a block; `</ui>` on a line of its own ends it before Markdown goes on. Root attributes: `title="…"`, `layout="page"` for a wide view.
- Attributes: `name="text"` (may contain `{expr}`), a bare `name` for true, and `name={…}` for a number, an expression, an object `{key: value}` or a list, as in `items={["a", "b"]}`.
- Text between tags is content: `<text>Markdown with {expr}</text>`. `code`, `diagram`, `math`, `copy` and `html` take raw text; close `<html>` too.
- `<state a={1} b="x"/>` declares values that inputs change, `<let total={a * 2}/>` computed ones; both go directly inside `<ui>`.
- `src` is a file path in your working directory. `table` and `chart` read CSV, TSV or JSON from it, in place of `rows` or `series`."""

_EXPRESSIONS = """#### Expressions
Numbers, strings, lists, objects; names from state, `let` and `each` (`index` too); `.key` and `[i]`; `+ - * / % **`, comparisons, `and or not`, `a ? b : c`. Functions: round floor ceil abs min max sum avg len pow sqrt clamp fmt pct range join keys values str num. `range(5).map(i => i * rate)` makes a list; `fmt(x, 2)` groups thousands; `pct(0.25)` is `25%`."""

_EXAMPLE = """#### Example
The cache halves the time of a search in a large index. How large it should be depends on your memory:
<ui title="Search time, ms">
<chart kind="bar" labels={["1k docs", "10k", "100k"]} series={[{name: "before", data: [12, 88, 910]}, {name: "after", data: [9, 41, 402]}]}/>
<state entries={200}/>
<let mb={entries * 0.16}/>
<grid columns={2}>
  <slider label="Entries" bind="entries" min={50} max={1000} step={50}/>
  <stat label="Memory">{fmt(mb)} MB</stat>
</grid>
<button send="Keep the cache at {entries} entries">Use this size</button>
</ui>"""

_ITEM_HINTS = {
    "options": "[strings or {value, label}]",
    "fields": "[{label, value}]",
    "columns": "[keys or {key, label, align, format: text|number|percent|currency|date, digits, currency}]",
    "rows": "[objects or arrays]",
    "series": "[{name, data}] (scatter data: [[x, y]]; heatmap: one series per row; gauge: data [value])",
    "items": "[…]",
    "trend": "[numbers] (a sparkline)",
}
_NODE_ITEM_HINTS = {
    ("chart", "x"): "label column",
    ("chart", "y"): "[value columns]",
    ("steps", "items"): "[strings or {title, detail, status: done|current|todo}]",
    ("timeline", "items"): "[strings or {title, date, detail, tone}]",
    ("tree", "items"): "[strings or {label, children, badge, open}]",
    ("gallery", "items"): "[src strings or {src, alt, caption}]",
    ("compare", "items"): "[{title, pros: [text], cons: [text], verdict}]",
}
_HIDDEN = {"button": {"send", "message", "data"}, "form": {"send", "message", "data"}}


def _prop_text(component: str, name: str, prop: Prop, brief: bool) -> str | None:
    if name in _HIDDEN.get(component, ()):
        return None
    if prop.kind in ("children", "tabs", "child"):
        return None
    if prop.choices == ICONS and component != "icon":
        shown = "a name of `icon`"
    elif prop.choices == TONES and brief:
        shown = "TONE"
    elif prop.kind == "enum":
        shown = "|".join(prop.choices)
    elif prop.kind in ("int", "num") and prop.low is not None:
        shown = f"{prop.low:g}-{prop.high:g}" if prop.high is not None else "num"
    elif (component, name) in _NODE_ITEM_HINTS:
        shown = _NODE_ITEM_HINTS[component, name]
    else:
        shown = {
            "text": "text",
            "literal": "string",
            "expr": "{expr}",
            "bool": "bool",
            "num": "num",
            "int": "int",
            "var": "state key",
            "name": "name",
            "src": "image file path or data:image/…",
            "file": "data file path",
            "url": "https://…",
            "list": _ITEM_HINTS.get(name, "[…]"),
            "map": "{…}",
            "setmap": "{key: expr}",
        }.get(prop.kind, prop.kind)
    star = "*" if prop.required else ""
    return f"{name}{star}: {shown}"


# Components whose props are loaded with ``info("ui:<name>")``; the rest are inline.
# ``EXAMPLES`` covers these and the inline components models most often get wrong.
ON_DEMAND = (
    "section",
    "accordion",
    "quote",
    "timeline",
    "progress",
    "tree",
    "image",
    "html",
    "math",
    "link",
    "icon",
    "gallery",
    "copy",
    "timer",
    "quiz",
    "date",
    "rating",
)

EXAMPLES = {
    "table": '<table columns={["item", {key: "price", format: "currency"}]} rows={[["Tea", 3.5], ["Cake", 6]]} sortable/>\n<table src="data/results.csv" sortable filter/>',
    "chart": '<chart kind="line" labels={["Jan", "Feb"]} series={[{name: "Sales", data: [3, 5]}]}/>\n<chart kind="bar" src="data/results.csv" x="month" y={["sales", "returns"]}/>',
    "section": '<section title="Details">\n  <text>Background the reader may skip.</text>\n</section>',
    "accordion": '<accordion title="Why it works"><text>Each step halves the range.</text></accordion>',
    "quote": '<quote cite="PEP 20">Readability counts.</quote>',
    "timeline": '<timeline items={[{title: "v1.0", date: "2024-03", detail: "First release"}, {title: "v2.0", date: "2025-01", tone: "success"}]}/>',
    "progress": '<progress label="Migrated" value={34} max={50}/>\n<progress label="Coverage" value={0.82} max={1} style="ring" tone="success"/>',
    "tree": '<tree items={[{label: "src", open: true, children: ["main.py", {label: "utils", children: ["io.py"]}]}, "README.md"]}/>',
    "image": '<image src="out/plot.png" alt="Loss curve" width={480}/>',
    "html": '<html title="Angle of the ramp" height={120}>\n<svg viewBox="0 0 200 60" fill="none" stroke="var(--kt-accent-text)"><path d="M10 50H190L190 20Z"/></svg>\n</html>',
    "math": "<math display>\\int_0^1 x^2\\,dx = \\tfrac{1}{3}</math>",
    "link": '<link href="https://docs.python.org/3/library/asyncio.html">asyncio docs</link>',
    "icon": '<stack direction="row" gap="sm"><icon name="check"/><text>Tests pass</text></stack>',
    "gallery": '<gallery columns={3} items={[{src: "shots/login.png", caption: "Login"}, "shots/home.png"]}/>',
    "compare": '<compare items={[{title: "SQLite", pros: ["No server"], cons: ["One writer"], verdict: "Good for one app"}, {title: "Postgres", pros: ["Concurrent writes"], cons: ["A server to run"]}]}/>',
    "copy": '<copy label="Install">pip install kohakuterrarium</copy>',
    "timer": '<timer mode="countdown" seconds={300} label="Break"/>',
    "quiz": '<quiz options={["O(n)", "O(log n)", "O(1)"]} answer="O(log n)" explain="Each step halves the range.">Time of a binary search?</quiz>',
    "date": '<state due="2026-11-01"/>\n<date label="Due" bind="due"/>\n<text>Due on {due}</text>',
    "rating": '<state score={0}/>\n<rating label="How useful?" bind="score" max={5}/>\n<button send="I rate it {score}/5">Send rating</button>',
}


def component_line(name: str, brief: bool = False) -> str:
    """One reference line for a component: its props, text child and children. ``brief``
    names the tones instead of listing them."""
    component = COMPONENTS[name]
    parts = [
        text
        for key, prop in component.props.items()
        if (text := _prop_text(name, key, prop, brief)) is not None
    ]
    if name in ("button", "form"):
        parts.append("send: text sent as the user's message")
    target = TEXT_CHILD.get(name) or RAW_CHILD.get(name)
    kinds = {p.kind for p in component.props.values()}
    if target is not None:
        raw = " (raw)" if name in RAW_CHILD else ""
        parts.append(f"text child{raw} = {target}")
    elif kinds & {"children", "tabs"}:
        parts.append("tab children" if "tabs" in kinds else "children")
    elif "child" in kinds:
        parts.append("children repeat per item")
    return f"- `{name}`" + (": " + "; ".join(parts) if parts else "")


def component_lines(names: list[str]) -> list[str]:
    """Brief reference lines for ``names``, in spec order."""
    return [component_line(name, brief=True) for name in COMPONENTS if name in names]


def component_doc(name: str) -> str | None:
    """What ``info("ui:<name>")`` returns: the props line and an example."""
    if name not in COMPONENTS:
        return None
    parts = [
        f"# ui:{name}",
        "Props (* required; every component also takes `visible`):",
        component_line(name),
    ]
    if name in EXAMPLES:
        parts.append(f"Example:\n<ui>\n{EXAMPLES[name]}\n</ui>")
    return "\n\n".join(parts)


def inline_ui_section(on_demand: bool = True, html: bool = True) -> str:
    """The inline-components part: when to use them, syntax, components, example.

    With ``on_demand`` the ``ON_DEMAND`` components are named in one line and
    their props come from ``info``; without it every component is inline.
    ``html=False`` leaves out the ``html`` component, for clients that run no
    app frames.
    """
    shown = [n for n in COMPONENTS if html or n != "html"]
    inline = [n for n in shown if not (on_demand and n in ON_DEMAND)]
    components = (
        "#### Components (* required; every component also takes `visible`; "
        f"TONE is {'|'.join(TONES)})\n" + "\n".join(component_lines(inline))
    )
    if on_demand:
        names = ", ".join(f"`{n}`" for n in shown if n in ON_DEMAND)
        components += (
            f"\n- More, ready to use: {names}. Before the first use of one in "
            "a conversation, call `info` with `ui:<name>` for its props and an "
            "example."
        )
    intro = _INTRO.replace("{chart}", _CHART_PART if html else "")
    intro = intro.replace("{html}", _HTML_LINE if html else "")
    syntax = (
        _SYNTAX
        if html
        else _SYNTAX.replace(
            "`math`, `copy` and `html` take raw text; close `<html>` too",
            "`math` and `copy` take raw text",
        )
    )
    return "\n\n".join([intro, syntax, components, _EXPRESSIONS, _EXAMPLE])


__all__ = [
    "EXAMPLES",
    "ON_DEMAND",
    "component_doc",
    "component_line",
    "component_lines",
    "inline_ui_section",
]
