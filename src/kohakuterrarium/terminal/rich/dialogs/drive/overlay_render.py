"""Rendering for :class:`DriveOverlay`.

These helpers are read-only views over overlay state.
"""

from io import StringIO
from typing import TYPE_CHECKING, Any

from rich.cells import cell_len, set_cell_size
from rich.console import Console, Group, RenderableType
from rich.panel import Panel
from rich.text import Text

from kohakuterrarium.terminal.ktui.words import say
from kohakuterrarium.terminal.rich.dialogs.drive.format import (
    durability_label,
    last_change,
    last_change_at,
    next_wake,
    owner_assignee,
    scope_label,
    standing_meta,
    warning_badges,
)
from kohakuterrarium.terminal.rich.dialogs.hints import key_hints
from kohakuterrarium.terrarium.drive.standing import stop_text

if TYPE_CHECKING:
    from kohakuterrarium.terminal.rich.dialogs.drive.overlay import DriveOverlay

VISIBLE_ROWS = 10
# What the state of a drive may take of its row; the detail has all of it.
STATE_CELLS = 28


def render_drive_overlay(overlay: "DriveOverlay", width: int) -> str:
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


def _build_panel(overlay: "DriveOverlay") -> RenderableType:
    header = _render_header(overlay)
    if overlay.mode == "confirm":
        body = _render_confirm(overlay)
    elif overlay.mode == "progress":
        body = _render_progress(overlay)
    elif overlay.mode == "create":
        body = _render_create(overlay)
    elif overlay.mode == "detail":
        body = _render_detail(overlay)
    else:
        body = _render_list(overlay)

    lines: list[RenderableType] = [header, Text("")]
    if overlay._error:
        lines.append(Text(f"  {overlay._error}", style="bright_red"))
    lines.append(body)
    if overlay._flash:
        lines.append(Text(""))
        lines.append(Text(f"  {overlay._flash}", style="yellow"))
    lines.append(Text(""))
    lines.append(_render_hint(overlay.mode))
    return Panel(
        Group(*lines),
        title=Text(say("Drives"), style="bold magenta"),
        border_style="magenta",
        padding=(0, 1),
        expand=True,
    )


def _render_header(overlay: "DriveOverlay") -> Text:
    line = Text()
    line.append(f"{say('creature')}: ", style="dim")
    line.append(overlay.creature_label(), style="bold cyan")
    line.append(f"   {say('scope')}: ", style="dim")
    line.append(
        say("of this creature" if overlay.scope == "mine" else "whole graph"),
        style="bold cyan",
    )
    line.append(f"   {say('filter')}: ", style="dim")
    line.append(say(overlay.status_filter_label), style="bold cyan")
    line.append(f"   {_count_summary(overlay)}", style="dim")
    return line


def _count_summary(overlay: "DriveOverlay") -> str:
    active = sum(1 for r in overlay._rows if r["status"] in ("active", "waiting"))
    blocked = sum(1 for r in overlay._rows if r["status"] == "blocked")
    return say(
        "{n} shown · {active} active · {blocked} blocked",
        n=len(overlay._rows),
        active=active,
        blocked=blocked,
    )


def _render_list(overlay: "DriveOverlay") -> RenderableType:
    if not overlay._rows:
        return Text(f"  {say('No drives in this graph.')}", style="dim")
    rows: list[RenderableType] = []
    total = len(overlay._rows)
    cursor = overlay._cursor
    if total <= VISIBLE_ROWS:
        start, end = 0, total
    else:
        half = VISIBLE_ROWS // 2
        start = max(0, min(cursor - half, total - VISIBLE_ROWS))
        end = start + VISIBLE_ROWS
    if start > 0:
        rows.append(Text(f"  {say('↑ {n} more', n=start)}", style="dim bright_black"))
    said = (cell_len(standing_meta(row)[1]) for row in overlay._rows[start:end])
    state_width = min(STATE_CELLS, max(9, *said))
    for i in range(start, end):
        rows.append(_render_row(overlay._rows[i], i == cursor, state_width))
    if end < total:
        rows.append(
            Text(f"  {say('↓ {n} more', n=total - end)}", style="dim bright_black")
        )
    return Group(*rows)


def _render_row(row: dict[str, Any], selected: bool, state_width: int) -> Text:
    icon, label, style = standing_meta(row)
    line = Text()
    line.append(
        "  › " if selected else "    ", style="bold bright_cyan" if selected else "dim"
    )
    line.append(f"{icon} ", style=style)
    if cell_len(label) > state_width:
        label = set_cell_size(label, state_width - 1) + "…"
    line.append(set_cell_size(label, state_width) + " ", style=style)
    title = row["title"]
    if len(title) > 34:
        title = title[:33] + "…"
    line.append(
        title + " " * max(1, 35 - cell_len(title)), style="bold" if selected else ""
    )
    line.append(owner_assignee(row), style="dim")
    if change := last_change(row):
        line.append(f"  {change}", style="dim")
    for text, badge_style in warning_badges(row):
        line.append(f"  [{text}]", style=badge_style)
    wake = next_wake(row)
    if wake:
        line.append(f"  {say('next look {wake}', wake=wake)}", style="cyan")
    return line


def _render_detail(overlay: "DriveOverlay") -> RenderableType:
    row = overlay._detail_row
    if row is None:
        return Text(f"  {say('this drive no longer exists')}", style="dim")
    icon, label, style = standing_meta(row)
    rows: list[RenderableType] = []
    title_line = Text()
    title_line.append(f"  {icon} ", style=style)
    title_line.append(row["title"], style="bold")
    rows.append(title_line)
    rows.append(_field("id", row["drive_id"]))
    rows.append(_field("kind", f"{row['kind']}  ({say('revision')} {row['revision']})"))
    status_field = Text()
    status_field.append(f"    {say('state')}: ", style="dim")
    status_field.append(label, style=style)
    if row.get("status_reason"):
        status_field.append(f"  — {row['status_reason']}", style="dim")
    rows.append(status_field)
    if stopped := row.get("stopped"):
        rows.append(_field("why", stop_text(stopped, say)))
        if stopped["last"]:
            rows.append(_field("last result", stopped["last"]))
    if change := last_change_at(row):
        rows.append(_field("last change", change))
    rows.append(_field("owner → who does it", owner_assignee(row)))
    rows.append(_field("scope", scope_label(row)))
    rows.append(_field("priority", str(row.get("priority", 0))))
    rows.append(_field("durability", durability_label(row)))
    badges = warning_badges(row)
    if badges:
        warn = Text("    ! ", style="dim")
        for text, badge_style in badges:
            warn.append(f"[{text}] ", style=badge_style)
        rows.append(warn)
    wake = next_wake(row)
    if wake:
        rows.append(_field("next look", wake))
    rows.append(Text(""))
    rows.append(_render_progress_list(overlay))
    rows.append(Text(""))
    rows.append(_render_actions(overlay))
    return Group(*rows)


def _render_progress_list(overlay: "DriveOverlay") -> RenderableType:
    entries = overlay._detail_progress
    if not entries:
        return Text(f"    {say('Progress')}: -", style="dim")
    rows: list[RenderableType] = [Text(f"    {say('Progress')}:", style="dim")]
    for p in entries[-4:]:
        line = Text()
        line.append("      • ", style="dim")
        line.append(getattr(p, "summary", "")[:60])
        rows.append(line)
    return Group(*rows)


def _render_actions(overlay: "DriveOverlay") -> RenderableType:
    actions = overlay.enabled_actions()
    if not actions:
        return Text(f"    {say('nothing to do with this one any more')}", style="dim")
    line = Text("    ")
    for action in actions:
        line.append(f"[{action['key']}]", style="cyan")
        line.append(f" {say(action['label'])}   ", style="")
    return line


def _render_confirm(overlay: "DriveOverlay") -> RenderableType:
    confirm = overlay._confirm or {}
    action = confirm.get("action", {})
    row = overlay._detail_row or {}
    msg = f"{say(action.get('label', '?'))} · {row.get('title', '')}?"
    return Group(
        Text(""),
        Text(f"  {msg}", style="bold yellow"),
        Text(""),
        Text(f"  y {say('Yes')}   n/esc {say('No')}", style="dim"),
    )


def _render_progress(overlay: "DriveOverlay") -> RenderableType:
    return Group(
        Text(f"  {say('Progress to record')}:", style="bold"),
        Text(""),
        _cursor_line(overlay._progress_text),
        Text(""),
        Text(f"  {say('enter submit · esc cancel')}", style="dim"),
    )


def _render_create(overlay: "DriveOverlay") -> RenderableType:
    return Group(
        Text(
            f"  {say('New drive for {name}', name=overlay.creature_label())} "
            f"({say('goes on by itself until it is reached; /goal pause holds it')}):",
            style="bold",
        ),
        Text(""),
        _cursor_line(overlay._create_text),
        Text(""),
        Text(f"  {say('enter submit · esc cancel')}", style="dim"),
    )


def _cursor_line(text: str) -> Text:
    out = Text("  ")
    out.append(text or "", style="cyan")
    out.append("█", style="cyan")
    return out


def _field(label: str, value: str) -> Text:
    line = Text()
    line.append(f"    {say(label)}: ", style="dim")
    line.append(value)
    return line


def _render_hint(mode: str) -> Text:
    if mode == "list":
        segments = [
            ("↑↓", "choose"),
            ("tab", "scope"),
            ("m", "creature"),
            ("s", "filter"),
            ("n", "new drive"),
            ("enter", "open"),
            ("r", "read again"),
            ("esc", "close"),
        ]
    elif mode == "detail":
        segments = [
            ("p/r/w/c", "pause · resume · wake · cancel"),
            ("g", "log progress"),
            ("esc", "back"),
        ]
    elif mode == "confirm":
        segments = [("y", "do it"), ("n/esc", "cancel")]
    elif mode == "create":
        segments = [("type", "objective"), ("enter", "create"), ("esc", "cancel")]
    else:
        segments = [("type", "note"), ("enter", "send"), ("esc", "cancel")]
    return key_hints(segments)


__all__ = ["render_drive_overlay"]
