"""Model picker dialog — interactive selection rendered inside the live region.

When opened, the picker takes over the status area (live region) with a
scrollable list of available presets, grouped by provider. Up/Down moves
the cursor, Left/Right cycles the currently-selected variation on the
hovered row, Tab rotates which variation group is being cycled, Enter
applies the composed selector, Esc cancels.

The picker intentionally reuses the same data shape as the web
ModelSwitcher — `list_all()` returns dicts with model/provider/
variation_groups/selected_variations so UX is consistent across the
web frontend, TUI, and CLI.
"""

from io import StringIO
from typing import Any, Callable

from rich.console import Console, Group, RenderableType
from rich.panel import Panel
from rich.text import Text

from kohakuterrarium.terminal.ktui.models.items import DEFAULT
from kohakuterrarium.terminal.ktui.words import say

# Bound panel height while keeping the cursor inside a scrolling viewport.
VISIBLE_ROWS = 12


class ModelPicker:
    """Select a model preset and its variation options."""

    def __init__(
        self,
        load_presets: Callable[[], list[dict[str, Any]]],
        on_apply: Callable[[str], None],
    ) -> None:
        self._load = load_presets
        self._on_apply = on_apply
        self.visible = False
        self._entries: list[dict[str, Any]] = []
        # All models while some are left out of ``_entries``; a last row stands for these.
        self._all: list[dict[str, Any]] = []
        self._cursor = 0
        self._selections: dict[str, dict[str, str]] = {}
        self._group_cursor: dict[str, int] = {}

    def open(self) -> None:
        every = list(self._load())
        first = [e for e in every if e.get("front", True) and e.get("available", True)]
        self._entries = first or every
        self._all = every if len(self._entries) < len(every) else []
        # Provider-qualified keys prevent collisions between same-named presets.
        self._selections = {
            self._entry_key(e): dict(e.get("selected_variations") or {}) for e in every
        }
        self._group_cursor = {self._entry_key(e): 0 for e in every}
        self._cursor = 0
        for i, e in enumerate(self._entries):
            if e.get("is_default"):
                self._cursor = i
                break
        self.visible = True

    @staticmethod
    def _entry_key(entry: dict[str, Any]) -> str:
        """Unique key for a preset entry under the (provider, name) hierarchy."""
        provider = entry.get("provider") or entry.get("login_provider") or ""
        return f"{provider}/{entry['name']}" if provider else str(entry["name"])

    def close(self) -> None:
        self.visible = False

    def handle_key(self, key: str) -> bool:
        """Handle a picker key and report whether it was consumed."""
        if not self.visible:
            return False

        if key in ("up", "c-p"):
            self._move_cursor(-1)
            return True
        if key in ("down", "c-n"):
            self._move_cursor(1)
            return True
        if key in ("pageup",):
            self._move_cursor(-5)
            return True
        if key in ("pagedown",):
            self._move_cursor(5)
            return True
        if key in ("left",):
            self._cycle_variation(-1)
            return True
        if key in ("right",):
            self._cycle_variation(+1)
            return True
        if key in ("tab",):
            self._rotate_group(+1)
            return True
        if key in ("s-tab", "backtab"):
            self._rotate_group(-1)
            return True
        if key in ("enter",):
            self._apply()
            return True
        if key in ("escape",):
            self.close()
            return True
        return False

    def _current(self) -> dict[str, Any] | None:
        if not self._entries or self._on_more():
            return None
        return self._entries[max(0, min(self._cursor, len(self._entries) - 1))]

    def _on_more(self) -> bool:
        return bool(self._all) and self._cursor >= len(self._entries)

    def _show_all(self) -> None:
        shown = {self._entry_key(e) for e in self._entries}
        self._entries, self._all = self._all, []
        hidden = (self._entry_key(e) not in shown for e in self._entries)
        self._cursor = next((i for i, new in enumerate(hidden) if new), 0)

    def _move_cursor(self, delta: int) -> None:
        if not self._entries:
            return
        last = len(self._entries) - (0 if self._all else 1)
        self._cursor = max(0, min(last, self._cursor + delta))

    def _current_group_names(self, entry: dict[str, Any]) -> list[str]:
        return sorted((entry.get("variation_groups") or {}).keys())

    def _cycle_variation(self, delta: int) -> None:
        entry = self._current()
        if entry is None:
            return
        groups = self._current_group_names(entry)
        if not groups:
            return
        key = self._entry_key(entry)
        group_idx = self._group_cursor.get(key, 0) % len(groups)
        group = groups[group_idx]
        options = list(entry["variation_groups"].get(group) or {})
        if not options:
            return
        own = self._own_option(entry, group)
        if not own:
            options.insert(0, own)
        selection = self._selections.setdefault(key, {})
        chosen = selection.get(group) or own
        i = options.index(chosen) if chosen in options else 0
        selection[group] = options[(i + delta) % len(options)]

    @staticmethod
    def _own_option(entry: dict[str, Any], group: str) -> str:
        """What holds for ``group`` while nothing is chosen; empty is up to the provider."""
        return (entry.get("selected_variations") or {}).get(group) or ""

    def _rotate_group(self, delta: int) -> None:
        entry = self._current()
        if entry is None:
            return
        groups = self._current_group_names(entry)
        if not groups:
            return
        key = self._entry_key(entry)
        idx = self._group_cursor.get(key, 0)
        idx = (idx + delta) % len(groups)
        self._group_cursor[key] = idx

    def _apply(self) -> None:
        if self._on_more():
            self._show_all()
            return
        entry = self._current()
        if entry is None:
            self.close()
            return
        selector = self._compose_selector(entry)
        self.close()
        try:
            self._on_apply(selector)
        except Exception:
            # Picker closure remains atomic; command dispatch reports downstream errors.
            pass

    def _compose_selector(self, entry: dict[str, Any]) -> str:
        """Build a provider-qualified selector with chosen variations."""
        identifier = self._entry_key(entry)
        key = identifier
        selection = self._selections.get(key) or {}
        parts = [f"{g}={o}" for g, o in sorted(selection.items()) if o]
        if not parts:
            return identifier
        return f"{identifier}@" + ",".join(parts)

    def render(self, width: int) -> str:
        """Render the picker to ANSI text of *width* columns."""
        if not self.visible or not self._entries:
            return ""
        panel = self._build_panel()
        buf = StringIO()
        console = Console(
            file=buf,
            force_terminal=True,
            color_system="truecolor",
            width=max(40, width),
            legacy_windows=False,
            soft_wrap=False,
            emoji=False,
        )
        console.print(panel, end="")
        return buf.getvalue().rstrip("\n")

    def _viewport_bounds(self) -> tuple[int, int]:
        """Return viewport bounds that keep the cursor visible."""
        total = len(self._entries)
        if total <= VISIBLE_ROWS:
            return 0, total
        half = VISIBLE_ROWS // 2
        start = max(0, min(self._cursor - half, total - VISIBLE_ROWS))
        end = start + VISIBLE_ROWS
        return start, end

    def _build_panel(self) -> RenderableType:
        rows: list[RenderableType] = []
        start, end = self._viewport_bounds()
        total = len(self._entries)

        if start > 0:
            rows.append(
                Text(f"  {say('↑ {n} more', n=start)}", style="dim bright_black")
            )

        prev_provider = None
        for i in range(start, end):
            entry = self._entries[i]
            if entry["provider"] != prev_provider:
                if prev_provider is not None:
                    rows.append(Text(""))
                rows.append(Text(f"  {entry['provider']}", style="bold magenta"))
                prev_provider = entry["provider"]
            rows.append(self._render_row(entry, i == self._cursor))

        if end < total:
            rows.append(
                Text(f"  {say('↓ {n} more', n=total - end)}", style="dim bright_black")
            )
        if self._all:
            mark = "  › " if self._on_more() else "    "
            text = mark + say("{n} more models", n=len(self._all) - total)
            rows.append(Text(""))
            rows.append(Text(text, style="bold" if self._on_more() else "dim"))

        hint = Text()
        hint.append("↑↓", style="cyan")
        hint.append(f" {say('choose')}  ", style="dim")
        hint.append("←→", style="cyan")
        hint.append(f" {say('option')}  ", style="dim")
        hint.append("tab", style="cyan")
        hint.append(f" {say('next field')}  ", style="dim")
        hint.append("enter", style="cyan")
        hint.append(f" {say('take it')}  ", style="dim")
        hint.append("esc", style="cyan")
        hint.append(f" {say('cancel')}", style="dim")

        selector_line = Text()
        current = self._current()
        if current is not None:
            selector_line.append("  → ", style="dim")
            selector_line.append(self._compose_selector(current), style="bold cyan")

        body = Group(*rows, Text(""), selector_line, Text(""), hint)
        title = Text(say("Switch Model"), style="bold magenta")
        return Panel(
            body,
            title=title,
            border_style="magenta",
            padding=(0, 1),
            expand=True,
        )

    def _render_row(self, entry: dict[str, Any], selected: bool) -> Text:
        line = Text()
        if selected:
            line.append("  › ", style="bold bright_cyan")
        elif entry.get("is_default"):
            line.append("  ✓ ", style="green")
        else:
            line.append("    ", style="dim")
        name_style = "bold" if selected else ""
        if not entry.get("available", True):
            name_style = "dim"
        line.append(entry["name"], style=name_style)

        # Highlight the variation group currently controlled by Left/Right.
        groups = self._current_group_names(entry)
        if groups:
            key = self._entry_key(entry)
            group_idx = self._group_cursor.get(key, 0) % len(groups)
            selection = self._selections.get(key) or {}
            for i, group in enumerate(groups):
                own = self._own_option(entry, group)
                option = selection.get(group) or own or DEFAULT
                chip_style = (
                    "cyan bold" if selected and i == group_idx else "bright_black"
                )
                line.append(f"  [{group}=", style=chip_style)
                line.append(option, style=chip_style)
                line.append("]", style=chip_style)

        if not entry.get("available", True):
            gone = entry.get("provider_missing")
            why = say("its provider is gone" if gone else "unavailable")
            line.append(f"  ({why})", style="dim yellow")
        return line

    def current_selector(self) -> str:
        current = self._current()
        if current is None:
            return ""
        return self._compose_selector(current)
