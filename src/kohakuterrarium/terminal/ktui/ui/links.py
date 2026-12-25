"""kt.ui links, icons and what only a browser can draw."""

from typing import Any

from kohakutui.ui import Button, Code, Columns, Stack, Text

from kohakuterrarium.builtins.kt_ui.fallback_extra import html_summary
from kohakuterrarium.terminal.ktui.ui.mount import Box
from kohakuterrarium.terminal.ktui.ui.values import text, tone_of
from kohakuterrarium.terminal.ktui.words import say

ICONS = {
    "check": "✓",
    "close": "✗",
    "warning": "▲",
    "info": "ℹ",
    "error": "✗",
    "help": "?",
    "star": "★",
    "heart": "♥",
    "time": "◷",
    "lightning": "ϟ",
    "flag": "⚑",
    "link": "↗",
    "lock": "⚿",
    "email": "✉",
    "idea": "✦",
}
OPEN = "open in browser ↗"
# what a view is called that names itself nowhere
UNNAMED = "custom view"
NO_BROWSER = "no KT server runs this session, so a browser cannot show it"
# the longest value that stands on one row with its button
COPY_ROW = 48


def push_button(parent: Box, label: str, tone: str | None = None) -> Box:
    """``[ label ]``, which keeps its width when it takes the keys."""
    return parent.add(Button(segments=[f"[ {label} ]"], separator=" ", tone=tone))


def _link(parent: Box, node: dict, scope: dict) -> None:
    ui = parent.ui
    href = text(node.get("href"), scope)
    label = f"{text(node.get('label'), scope) or href} ↗"
    as_button = node.get("style") == "button"
    if ui is None or not ui.live or not ui.opens(href):
        shown = f"[ {label} ]" if as_button else label
        parent.add(Text(shown, link=href or None, tone="accent"))
        return
    if as_button:
        drawn = push_button(parent, label)
    else:
        drawn = parent.add(Button(segments=[label], separator=" "))
    ui.on_select(drawn.spec, ui.key(node, scope), lambda _: ui.open(href))


def _icon(parent: Box, node: dict, scope: dict) -> None:
    glyph = ICONS.get(node.get("name", ""))
    runs: list[dict[str, Any]] = []
    if glyph:
        runs.append({"text": glyph, "tone": tone_of(node) or "muted"})
    if node.get("label"):
        lead = " " if glyph else ""
        runs.append({"text": f"{lead}{text(node['label'], scope)}"})
    if runs:
        parent.add(Text(spans=runs))


def _copy(parent: Box, node: dict, scope: dict) -> None:
    ui = parent.ui
    value = text(node.get("value"), scope)
    label = text(node.get("label"), scope)
    if "\n" in value or len(value) > COPY_ROW:
        row = parent.add(Stack(gap=0))
        if label:
            row.add(Text(label, tone="muted"))
        row.add(Code(value=value))
    else:
        row = parent.add(Columns(gap=2, pack=True))
        if label:
            row.add(Text(label, tone="muted"))
        row.add(Text(value, tone="code"))
    if ui is not None and ui.live:
        drawn = push_button(row, say("copy"))
        ui.on_select(drawn.spec, ui.key(node, scope), lambda _: ui.copy(value))


def browser_button(parent: Box, node: dict, scope: dict) -> bool:
    """Offers the block of ``node`` in a browser; False where none can show it."""
    ui = parent.ui
    if ui is None or not ui.live or ui.web is None:
        return False
    drawn = push_button(parent, say(OPEN))
    ui.on_select(drawn.spec, ui.key(node, scope), lambda _: ui.open(ui.web))
    return True


def _html(parent: Box, node: dict, scope: dict) -> None:
    title = html_summary(node.get("source"), text(node.get("title"), scope))
    if title == UNNAMED:
        title = say(UNNAMED)
    box = parent.add(Stack(gap=0))
    note = {"text": say("   an HTML view, for the browser"), "tone": "muted"}
    box.add(Text(spans=[{"text": title, "bold": True}, note]))
    if not browser_button(box, node, scope):
        box.add(Text(say(NO_BROWSER), tone="muted"))


HANDLERS = {"link": _link, "icon": _icon, "copy": _copy, "html": _html}

__all__ = ["HANDLERS", "browser_button", "push_button"]
