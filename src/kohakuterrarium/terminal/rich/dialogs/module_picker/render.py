"""Rendering helpers for :class:`ModulePicker`.

These helpers are read-only views over module-picker state.
"""

from io import StringIO
from typing import TYPE_CHECKING, Any

from rich.console import Console, Group, RenderableType
from rich.panel import Panel
from rich.text import Text

from kohakuterrarium.terminal.ktui.words import many, say
from kohakuterrarium.terminal.rich.dialogs.hints import key_hints
from kohakuterrarium.terminal.rich.dialogs.module_picker.model import (
    DEFAULT_TAB_ORDER,
    TAB_LABELS,
    ModuleEntry,
    ModuleFormField,
    ModuleFormState,
)

if TYPE_CHECKING:
    from kohakuterrarium.terminal.rich.dialogs.module_picker.picker import (
        ModulePicker,
    )


VISIBLE_ROWS = 10


def render_overlay(overlay: "ModulePicker", width: int) -> str:
    if not overlay.visible:
        return ""
    buf = StringIO()
    console = Console(
        file=buf,
        force_terminal=True,
        color_system="truecolor",
        width=max(50, width),
        legacy_windows=False,
        soft_wrap=False,
        emoji=False,
    )
    console.print(_build_panel(overlay), end="")
    return buf.getvalue().rstrip("\n")


def _build_panel(overlay: "ModulePicker") -> RenderableType:
    tab_line = _render_tab_line(overlay)
    if overlay.mode == "form":
        body = _render_form_body(overlay._form)
    else:
        body = _render_list_body(overlay)
    flash_line = Text()
    if overlay._flash:
        flash_line.append("  " + overlay._flash, style="yellow")
    hint = _render_hint(overlay)
    panel_body = Group(tab_line, Text(""), body, Text(""), flash_line, hint)
    title_text = (
        say("Modules")
        if overlay.mode == "list"
        else f"{say('Edit')} · {overlay._form.title if overlay._form else ''}"
    )
    return Panel(
        panel_body,
        title=Text(title_text, style="bold magenta"),
        border_style="magenta",
        padding=(0, 1),
        expand=True,
    )


def _render_tab_line(overlay: "ModulePicker") -> Text:
    line = Text()
    order = list(DEFAULT_TAB_ORDER)
    for tid in overlay._entries_by_type:
        if tid not in order:
            order.append(tid)
    for i, tid in enumerate(order):
        label = say(TAB_LABELS.get(tid, tid))
        count = len(overlay._entries_by_type.get(tid) or [])
        chip = f" {label} ({count}) "
        if tid == overlay.active_type:
            line.append(chip, style="bold cyan reverse")
        elif count == 0:
            line.append(chip, style="dim bright_black")
        else:
            line.append(chip, style="dim")
        if i < len(order) - 1:
            line.append("│", style="bright_black")
    return line


def _render_list_body(overlay: "ModulePicker") -> RenderableType:
    rows: list[RenderableType] = []
    entries = overlay._entries_by_type.get(overlay.active_type) or []
    if not entries:
        rows.append(
            Text(
                f"  {say('This creature has none.')}",
                style="dim italic",
            )
        )
        return Group(*rows)

    cursor = overlay._cursor.get(overlay.active_type, 0)
    total = len(entries)
    if total <= VISIBLE_ROWS:
        start, end = 0, total
    else:
        half = VISIBLE_ROWS // 2
        start = max(0, min(cursor - half, total - VISIBLE_ROWS))
        end = start + VISIBLE_ROWS

    if start > 0:
        rows.append(Text(f"  {say('↑ {n} more', n=start)}", style="dim bright_black"))

    # Mixed plugin states receive sub-headings within the visible window.
    show_groups = (
        overlay.active_type == "plugin"
        and any(m.enabled is True for m in entries)
        and any(m.enabled is False for m in entries)
    )
    last_group: bool | None = None
    for i in range(start, end):
        m = entries[i]
        if show_groups and m.enabled != last_group:
            label = say("Enabled" if m.enabled else "Disabled")
            if last_group is not None:
                rows.append(Text(""))
            rows.append(Text(f"  {label}", style="bold magenta"))
            last_group = m.enabled
        rows.append(_render_row(m, i == cursor))
    if end < total:
        rows.append(
            Text(f"  {say('↓ {n} more', n=total - end)}", style="dim bright_black")
        )
    return Group(*rows)


def _render_row(m: ModuleEntry, selected: bool) -> Text:
    line = Text()
    prefix = "  › " if selected else "    "
    line.append(prefix, style="bold bright_cyan" if selected else "dim")

    if m.enabled is True and m.held:
        line.append("◌ ", style="dim")
    elif m.enabled is True:
        line.append("● ", style="green")
    elif m.enabled is False:
        line.append("○ ", style="dim")
    else:
        line.append("· ", style="dim")

    name_style = "bold" if selected else ""
    line.append(m.called or m.name, style=name_style)

    if m.priority is not None:
        line.append(f"  p{m.priority}", style="dim cyan")
    if m.schema:
        n = len(m.schema)
        line.append(f"  {many(n, '{n} option', '{n} options')}", style="dim")
    if m.origin:
        line.append(f"  {m.origin}", style="dim cyan")
    if m.held:
        line.append(f"  {m.held}", style="dim")

    if selected and m.description:
        # Selected descriptions remain single-line to preserve row density.
        text = m.description.replace("\n", " ")
        if len(text) > 60:
            text = text[:57] + "…"
        line.append(f"   {text}", style="dim italic")
    return line


def _render_form_body(form: "ModuleFormState | None") -> RenderableType:
    if form is None:
        return Text("")
    rows: list[RenderableType] = [
        Text(f"  {form.title}", style="bold magenta"),
        Text(""),
    ]
    for i, fld in enumerate(form.fields):
        rows.append(_render_field_row(fld, i == form.cursor))
    if form.message:
        rows.append(Text(""))
        rows.append(Text(f"  ! {form.message}", style="red"))
    return Group(*rows)


def _render_field_row(fld: "ModuleFormField", is_current: bool) -> Text:
    line = Text()
    prefix = "  › " if is_current else "    "
    line.append(prefix, style="bright_cyan" if is_current else "dim")
    line.append(f"{fld.label}", style="bold" if is_current else "")
    line.append(f"  ({say(fld.kind)})", style="dim")
    line.append("  ")
    line.append_text(_render_value(fld, is_current))
    if fld.error:
        line.append(f"   ✗ {fld.error}", style="red")
    elif fld.doc and is_current:
        doc = fld.doc.replace("\n", " ")
        if len(doc) > 80:
            doc = doc[:77] + "…"
        line.append(f"   {doc}", style="dim")
    return line


def _render_value(fld: "ModuleFormField", is_current: bool) -> Text:
    out = Text()
    if fld.options:
        for opt in fld.options:
            if opt == fld.value:
                out.append(f"[{opt}]", style="cyan bold")
            else:
                out.append(f" {opt} ", style="dim")
        for opt in fld.unavailable:
            out.append(f" {opt} ({say('unavailable')}) ", style="dim red")
        return out
    if fld.kind == "bool":
        for opt in ("true", "false"):
            if opt == fld.value:
                out.append(f"[{opt}]", style="cyan bold")
            else:
                out.append(f" {opt} ", style="dim")
        return out
    value = fld.value or ""
    if fld.kind in ("list", "dict") and value:
        # Summarize multiline values without expanding a field beyond one row.
        lines = value.split("\n")
        display = lines[0][:40] + ("…" if len(lines[0]) > 40 else "")
        if len(lines) > 1:
            display += (
                f"   {many(len(lines) - 1, '… {n} more line', '… {n} more lines')}"
            )
        out.append(display, style="cyan" if is_current else "")
    elif not value:
        out.append(say("(empty)"), style="dim italic")
    else:
        out.append(value, style="cyan" if is_current else "")
    if is_current:
        out.append("█", style="cyan")
    return out


def _render_hint(overlay: "ModulePicker") -> Text:
    if overlay.mode == "list":
        segments: list[tuple[str, str]] = [
            ("↑↓", "choose"),
            ("tab", "next page"),
            ("enter", "edit"),
            ("t", "on/off"),
            ("esc", "close"),
        ]
    else:
        segments = [
            ("tab/↑↓", "field"),
            ("←→", "choose or edit"),
            ("enter", "next field, then save"),
            ("esc", "cancel"),
        ]
    return key_hints(segments)


_ = Any
