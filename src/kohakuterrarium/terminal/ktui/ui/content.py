"""kt.ui text, figures and lists."""

from collections.abc import Sequence

from kohakutui.ui import (
    KV,
    Code,
    Columns,
    Divider,
    Frame,
    Markdown,
    Progress,
    Stack,
    Text,
)
from rich.cells import cell_len

from kohakuterrarium.builtins.kt_ui.fallback import node_text
from kohakuterrarium.builtins.kt_ui.salvage import LEFT_OUT
from kohakuterrarium.builtins.kt_ui.shapes import is_safe_src
from kohakuterrarium.builtins.kt_ui.values import to_display
from kohakuterrarium.terminal.ktui.ui.slot import Slot
from kohakuterrarium.terminal.ktui.ui.values import (
    TONES,
    flag,
    is_number,
    items,
    number,
    padded,
    rich,
    text,
    tone_of,
)
from kohakuterrarium.terminal.ktui.view.calls.tool_bodies import image_cell
from kohakuterrarium.terminal.ktui.words import say

STEP_MARKS = {
    "done": ("✓ ", "ok", {"tone": "muted"}),
    "current": ("● ", "accent", {"bold": True}),
    "todo": ("○ ", "muted", {"tone": "muted"}),
}
SPARK = "▁▂▃▄▅▆▇█"
SPARK_POINTS = 24
GALLERY_COLUMNS = 3


def _entries(node: dict, scope: dict) -> list[dict]:
    """``items`` where a plain value stands for an entry with that title."""
    return [
        item if isinstance(item, dict) else {"title": item}
        for item in items(node.get("items"), scope)
    ]


def _text(parent: Slot, node: dict, scope: dict) -> None:
    body = text(node.get("value"), scope)
    if flag(node.get("muted", False), scope) or node.get("size") == "sm":
        parent.add(Text(spans=rich(body, tone="muted")))
    else:
        parent.add(Markdown(source=body))


def _heading(parent: Slot, node: dict, scope: dict) -> None:
    level = number(node.get("level", 2), scope) or 2
    tone = "muted" if level >= 3 else None
    box = parent.add(Stack(gap=0))
    box.add(Text(spans=rich(text(node.get("value"), scope), bold=True, tone=tone)))
    if level < 2:
        box.add(Divider())


def _badge(parent: Slot, node: dict, scope: dict) -> None:
    shown = f" {text(node.get('value'), scope)} "
    run = {"text": shown, "tone": tone_of(node), "background": "raised"}
    parent.add(Text(spans=[run]))


def _spark(values: Sequence[float]) -> str:
    """The last values as one row of bars."""
    values = values[-SPARK_POINTS:]
    low, high = min(values), max(values)
    span = (high - low) or 1
    return "".join(SPARK[round((v - low) / span * (len(SPARK) - 1))] for v in values)


def _stat(parent: Slot, node: dict, scope: dict) -> None:
    label = text(node.get("label"), scope)
    hint = text(node.get("hint"), scope)
    tone = tone_of(node)
    trend = [v for v in items(node.get("trend"), scope) if is_number(v)]
    shown = [{"text": text(node.get("value"), scope), "bold": True, "tone": tone}]
    if trend:
        shown.append({"text": f"   {_spark(trend)}", "tone": tone or "muted"})
    box = parent.add(Stack(gap=0))
    named = [{"text": label, "tone": "muted"}]
    if label and parent.kind == "columns":
        # one of several side by side: the numbers stand under their names
        box.add(Text(spans=named))
    elif label:
        shown = [*named, {"text": "  "}, *shown]
    box.add(Text(spans=shown))
    if hint:
        box.add(Text(hint, tone="muted"))


def _callout(parent: Slot, node: dict, scope: dict) -> None:
    title = text(node.get("title"), scope) or None
    tone = tone_of(node, "info") or "muted"
    box = parent.add(Frame(bar=True, tone=tone, title=title))
    box.add(Markdown(source=text(node.get("value"), scope)))


def _quote(parent: Slot, node: dict, scope: dict) -> None:
    runs = rich(text(node.get("value"), scope), italic=True)
    if node.get("cite"):
        runs.append({"text": f"  {text(node['cite'], scope)}", "tone": "muted"})
    parent.add(Frame(bar=True, tone="muted")).add(Text(spans=runs))


def _steps(parent: Slot, node: dict, scope: dict) -> None:
    current = number(node.get("current"), scope)
    box = parent.add(Stack(gap=0))
    for index, entry in enumerate(_entries(node, scope)):
        status = entry.get("status")
        if status is None and current is not None:
            status = (
                "done" if index < current else "current" if index == current else "todo"
            )
        mark, tone, style = STEP_MARKS.get(status or "todo", STEP_MARKS["todo"])
        runs = [{"text": mark, "tone": tone}]
        runs += rich(to_display(entry.get("title")), **style)
        if entry.get("detail"):
            runs.append({"text": f"   {to_display(entry['detail'])}", "tone": "muted"})
        box.add(Text(spans=runs, hang=2))


def _timeline(parent: Slot, node: dict, scope: dict) -> None:
    entries = _entries(node, scope)
    dates = [to_display(e.get("date")) if e.get("date") else "" for e in entries]
    dated = any(dates)
    box = parent.add(Stack(gap=0))
    rows = zip(entries, padded(dates))
    for entry, date in rows:
        runs = [{"text": f"{date}  ", "tone": "muted"}] if dated else []
        runs.append({"text": "● ", "tone": TONES.get(entry.get("tone")) or "muted"})
        runs += rich(to_display(entry.get("title")))
        if entry.get("detail"):
            runs.append({"text": f"   {to_display(entry['detail'])}", "tone": "muted"})
        box.add(Text(spans=runs, hang=cell_len(date) + 4 if dated else 2))


def _progress(parent: Slot, node: dict, scope: dict) -> None:
    total, done = number(node.get("max", 100), scope), number(node.get("value"), scope)
    if total is None or done is None:
        parent.add(Text(node_text(node, scope)))
        return
    label = text(node.get("label"), scope)
    bar = Progress(value=done, total=total, label=label, tone=tone_of(node), still=True)
    parent.add(bar)


def _kv(parent: Slot, node: dict, scope: dict) -> None:
    fields = [
        {"label": to_display(f.get("label")), "value": to_display(f.get("value"))}
        for f in items(node.get("fields"), scope)
        if isinstance(f, dict)
    ]
    count = int(number(node.get("columns"), scope) or 1)
    if count < 2 or len(fields) < 2:
        parent.add(KV(fields=fields))
        return
    row = parent.add(Columns(count=count, gap=3, min_width=20))
    size = -(-len(fields) // count)
    for at in range(0, len(fields), size):
        row.add(KV(fields=fields[at : at + size]))


def _list(parent: Slot, node: dict, scope: dict) -> None:
    ordered = flag(node.get("ordered", False), scope)
    entries = items(node.get("items"), scope)
    marks = [f"{i + 1}. " if ordered else "• " for i in range(len(entries))]
    box = parent.add(Stack(gap=0))
    for mark, entry in zip(padded(marks, right=True), entries):
        runs = [{"text": mark, "tone": "muted"}, *rich(to_display(entry))]
        box.add(Text(spans=runs, hang=cell_len(mark)))


def _code(parent: Slot, node: dict, scope: dict) -> None:
    value = text(node.get("value"), scope)
    if parent.ui is not None and parent.ui.line:
        parent.add(Text(value, tone="muted"))
    else:
        parent.add(Code(value=value, lang=node.get("lang")))


def _picture(parent: Slot, src: str, caption: str) -> None:
    """An image (or what stands for one that cannot be drawn) over its caption. A source
    that is not a data URL or a local file is named, never opened."""
    if not is_safe_src(src):
        parent.add(Text(say("[image: {what}]", what=caption or src)))
        return
    box = parent.add(Stack(gap=0))
    for child in image_cell(src, caption).children:
        box.add(child)
    if src.startswith("data:") and caption:
        box.add(Text(caption, tone="muted"))


def _image(parent: Slot, node: dict, scope: dict) -> None:
    _picture(parent, text(node.get("src"), scope), text(node.get("alt"), scope))


def _gallery(parent: Slot, node: dict, scope: dict) -> None:
    pictures = [
        item if isinstance(item, dict) else {"src": item}
        for item in items(node.get("items"), scope)
    ]
    count = number(node.get("columns"), scope) or min(len(pictures), GALLERY_COLUMNS)
    row = parent.add(Columns(count=int(count) or 1, gap=2, min_width=20))
    for item in pictures:
        caption = item.get("caption") or item.get("alt")
        _picture(row, text(item.get("src"), scope), text(caption, scope))


def _compare(parent: Slot, node: dict, scope: dict) -> None:
    entries = [i for i in items(node.get("items"), scope) if isinstance(i, dict)]
    count = min(len(entries), GALLERY_COLUMNS) or 1
    row = parent.add(Columns(count=count, gap=3, min_width=24, rule=True))
    for item in entries:
        box = row.add(Stack(gap=0))
        box.add(Text(to_display(item.get("title", "")), bold=True))
        for key, mark, tone in (("pros", "+ ", "ok"), ("cons", "− ", "danger")):
            lines = item.get(key) or []
            for line in lines if isinstance(lines, list) else [lines]:
                runs = [{"text": mark, "tone": tone}, *rich(to_display(line))]
                box.add(Text(spans=runs, hang=2))
        if item.get("verdict"):
            verdict = rich(to_display(item["verdict"]), tone="muted")
            box.add(Text(spans=[{"text": "→ ", "tone": "muted"}, *verdict], hang=2))


def _left_out(parent: Slot, node: dict, scope: dict) -> None:
    """A component that is wrong, once it is complete: while it streams it may be cut off."""
    if parent.ui is None or parent.ui.block.closed:
        why = say("{what} left out: {why}", what=node["what"], why=node["why"])
        runs = [{"text": "▲ ", "tone": "attention"}, {"text": why, "tone": "muted"}]
        parent.add(Text(spans=runs, hang=2))


HANDLERS = {
    "text": _text,
    "heading": _heading,
    "badge": _badge,
    "stat": _stat,
    "callout": _callout,
    "quote": _quote,
    "steps": _steps,
    "timeline": _timeline,
    "progress": _progress,
    "kv": _kv,
    "list": _list,
    "code": _code,
    "image": _image,
    "gallery": _gallery,
    "compare": _compare,
    LEFT_OUT: _left_out,
}

__all__ = ["HANDLERS"]
