"""Bus interactive overlay — Phase B confirm/ask_text/selection in CLI.

Modal-style overlay rendered inside the live region (same pattern as
``ModelPicker``). Captures keyboard input, shows the prompt + options,
and submits a :class:`UIReply` to the agent's output_router when the
user picks / submits / cancels.

Single class handles all three interactive event types — branching on
the OutputEvent's ``type`` field. A small queue lets multiple events
stack: when one is dismissed, the next one (if any) opens
automatically.
"""

from io import StringIO
from typing import Any

from rich.console import Console, Group, RenderableType
from rich.panel import Panel
from rich.text import Text

from kohakuterrarium.builtins.ktui.questions import said_options, said_prompt
from kohakuterrarium.builtins.ktui.words import say
from kohakuterrarium.modules.output.event import OutputEvent, UIReply
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# Lines a confirm panel needs around its detail: border, prompt, options, hint, composer and footer.
_CONFIRM_CHROME_LINES = 14
_MIN_DETAIL_LINES = 4


class BusInteractiveOverlay:
    """Queue interactive output events and submit keyboard-driven replies."""

    def __init__(
        self,
        get_router: Any,
        get_textarea_text: Any = None,
        clear_textarea: Any = None,
    ) -> None:
        # Router and textarea access are resolved lazily because app wiring is staged.
        self._get_router = get_router
        self._get_textarea_text = get_textarea_text
        self._clear_textarea = clear_textarea
        self.visible: bool = False
        self._queue: list[tuple[OutputEvent, Any]] = []
        self._current: OutputEvent | None = None
        self._current_router: Any = None

        self._option_index: int = 0
        self._detail_top: int = 0
        self._detail_page: int = _MIN_DETAIL_LINES
        self._multi_selected: set[str] = set()
        self.pending_event_ids: set[str] = set()
        self.on_reply: Any = None

    def on_supersede(self, event_id: str | None) -> None:
        if not event_id:
            return
        self.pending_event_ids.discard(event_id)
        self._queue = [
            (event, router) for event, router in self._queue if event.id != event_id
        ]
        if self._current is not None and self._current.id == event_id:
            self.close(dismiss_current=False)
        self._refresh_attention()

    def _refresh_attention(self) -> None:
        if self.on_reply:
            try:
                self.on_reply(None, bool(self.pending_event_ids))
            except Exception:
                pass

    def open(self, event: OutputEvent, *, router: Any = None) -> None:
        """Queue an event; open if nothing is currently displayed."""
        if event.id and event.id in self.pending_event_ids:
            return
        if event.id:
            self.pending_event_ids.add(event.id)
            self._refresh_attention()
        self._queue.append((event, router))
        if not self.visible:
            self._activate_next()

    def close(self, *, dismiss_current: bool = True) -> None:
        """Close the current event, optionally submitting cancellation."""
        if dismiss_current and self._current is not None:
            if not self._submit("cancel", values={}):
                return
        self._current = None
        self._current_router = None
        self.visible = False
        self._reset_state()
        if self._queue:
            self._activate_next()

    def _activate_next(self) -> None:
        if not self._queue:
            self.visible = False
            return
        self._current, self._current_router = self._queue.pop(0)
        self._reset_state()
        payload = self._current.payload or {}
        default_id = payload.get("default")
        options = self._options()
        if default_id and options:
            for i, opt in enumerate(options):
                if opt.get("id") == default_id:
                    self._option_index = i
                    break
        if self._current.type == "ask_text" and self._clear_textarea:
            default_text = str(payload.get("default", "") or "")
            try:
                self._clear_textarea(default_text)
            except Exception:
                pass
        if self._current.type == "selection" and bool(payload.get("multi", False)):
            if isinstance(default_id, list):
                self._multi_selected = {str(x) for x in default_id}
        self.visible = True

    def _reset_state(self) -> None:
        self._option_index = 0
        self._detail_top = 0
        self._multi_selected = set()

    def _options(self) -> list[dict[str, Any]]:
        """Return replyable options for the active event."""
        if self._current is None:
            return []
        payload = self._current.payload or {}
        if self._current.type == "card":
            actions = payload.get("actions") or []
            return [a for a in actions if a.get("style") != "link"]
        return said_options(payload)

    def handle_key(self, key: str) -> bool:
        """Consume a named key event. Returns ``True`` if consumed."""
        if not self.visible or self._current is None:
            return False
        et = self._current.type
        if et == "confirm":
            return self._handle_confirm_key(key)
        if et == "ask_text":
            return self._handle_ask_text_key(key)
        if et == "selection":
            return self._handle_selection_key(key)
        if et == "card":
            return self._handle_confirm_key(key)
        return False

    def handle_text(self, char: str) -> bool:
        """Leave printable text to the shared composer textarea."""
        return False

    def captures_input(self) -> bool:
        """Return False because printable input stays in the composer."""
        return False

    def _handle_confirm_key(self, key: str) -> bool:
        # The next render clamps the offset to the detail's length.
        if key in ("pageup", "pagedown"):
            step = self._detail_page if key == "pagedown" else -self._detail_page
            self._detail_top = max(0, self._detail_top + step)
            return True
        options = self._options()
        if not options:
            return False
        if key in ("left", "up"):
            self._option_index = (self._option_index - 1) % len(options)
            return True
        if key in ("right", "down", "tab"):
            self._option_index = (self._option_index + 1) % len(options)
            return True
        if key == "enter":
            opt = options[self._option_index]
            if self._submit(opt.get("id", "cancel"), values={}):
                self.close(dismiss_current=False)
            return True
        if key == "escape":
            self.close()
            return True
        if key.isdigit():
            idx = int(key) - 1
            if 0 <= idx < len(options):
                if self._submit(options[idx].get("id", "cancel"), values={}):
                    self.close(dismiss_current=False)
                return True
        return False

    def _own_words(self) -> bool:
        """Whether a choice also takes what stands in the composer."""
        return bool((self._current.payload or {}).get("question_id"))

    def _submit_text(self) -> bool:
        """Answer with the text of the shared composer; False when it is empty."""
        text = ""
        if self._get_textarea_text:
            try:
                text = self._get_textarea_text() or ""
            except Exception:
                text = ""
        if not text.strip():
            return False
        if self._clear_textarea:
            try:
                self._clear_textarea("")
            except Exception:
                pass
        if self._submit("submit", values={"text": text}):
            self.close(dismiss_current=False)
        return True

    def _handle_ask_text_key(self, key: str) -> bool:
        if key == "enter":
            self._submit_text()
            return True
        if key == "escape":
            if self._clear_textarea:
                try:
                    self._clear_textarea("")
                except Exception:
                    pass
            self.close()
            return True
        # Other named keys retain normal composer editing behavior.
        return False

    def _handle_selection_key(self, key: str) -> bool:
        options = self._options()
        if not options:
            return False
        multi = bool((self._current.payload or {}).get("multi", False))
        if self._own_words() and key in ("j", "k", "space"):
            return False
        if key in ("up", "k"):
            self._option_index = (self._option_index - 1) % len(options)
            return True
        if key in ("down", "j"):
            self._option_index = (self._option_index + 1) % len(options)
            return True
        if key == "space" and multi:
            opt_id = str(options[self._option_index].get("id", ""))
            if opt_id in self._multi_selected:
                self._multi_selected.discard(opt_id)
            else:
                self._multi_selected.add(opt_id)
            return True
        if key == "enter":
            if self._own_words() and self._submit_text():
                return True
            if multi:
                # Preserve the event's option order in submitted values.
                selected = [
                    str(o.get("id", ""))
                    for o in options
                    if str(o.get("id", "")) in self._multi_selected
                ]
                accepted = self._submit("submit", values={"selected": selected})
            else:
                opt = options[self._option_index]
                accepted = self._submit(
                    "submit",
                    values={"selected": str(opt.get("id", ""))},
                )
            if accepted:
                self.close(dismiss_current=False)
            return True
        if key == "escape":
            self.close()
            return True
        return False

    def _submit(self, action_id: str, values: dict[str, Any]) -> bool:
        if self._current is None:
            return False
        router = (
            self._current_router
            if self._current_router is not None
            else self._get_router()
        )
        if router is None:
            return False
        try:
            reply = UIReply(
                event_id=self._current.id or "",
                action_id=action_id,
                values=values,
            )
            submit = getattr(router, "submit_reply_with_status", None)
            if submit:
                result = submit(reply)
                accepted = (
                    bool(result[0]) if isinstance(result, tuple) else bool(result)
                )
            else:
                accepted = router.submit_reply(reply) is not False
            if accepted and self._current.id:
                self.pending_event_ids.discard(self._current.id)
                self._refresh_attention()
            return accepted
        except Exception as e:
            logger.warning(
                "BusInteractiveOverlay submit failed", error=str(e), exc_info=True
            )
            return False

    def render(self, width: int, height: int = 24) -> str:
        if not self.visible or self._current is None:
            return ""
        et = self._current.type
        panel: RenderableType
        if et == "confirm":
            panel = self._render_confirm(max(40, width), height)
        elif et == "ask_text":
            panel = self._render_ask_text()
        elif et == "selection":
            panel = self._render_selection()
        elif et == "card":
            panel = self._render_card()
        else:
            return ""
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

    def _detail_rows(self, detail: str, width: int, height: int) -> list[Text]:
        """The part of ``detail`` in view, with its position when it does not fit."""
        console = Console(width=width, file=StringIO(), emoji=False)
        lines = Text(detail, style="dim").wrap(console, width, overflow="fold")
        page = max(_MIN_DETAIL_LINES, height - _CONFIRM_CHROME_LINES)
        if len(lines) <= page:
            self._detail_top = 0
            return list(lines)
        self._detail_page = page - 1
        self._detail_top = min(self._detail_top, len(lines) - self._detail_page)
        end = self._detail_top + self._detail_page
        where = Text(style="dim")
        where.append(
            say(
                "lines {first}-{last} of {all}  ",
                first=self._detail_top + 1,
                last=end,
                all=len(lines),
            )
        )
        where.append("PgUp/PgDn", style="cyan")
        where.append(f" {say('read all')}", style="dim")
        return [*lines[self._detail_top : end], where]

    def _render_confirm(self, width: int, height: int) -> RenderableType:
        payload = self._current.payload or {}
        prompt = said_prompt(payload)
        detail = payload.get("detail", "")
        options = self._options()
        rows: list[RenderableType] = []
        if prompt:
            rows.append(Text(prompt, style="bold"))
        if detail:
            rows.extend(self._detail_rows(detail, width - 4, height))
        rows.append(Text(""))
        for i, opt in enumerate(options):
            label = opt.get("label", opt.get("id", "?"))
            style_map = {
                "primary": "bright_cyan",
                "secondary": "white",
                "danger": "bright_red",
            }
            base = style_map.get(opt.get("style", "secondary"), "white")
            line = Text()
            if i == self._option_index:
                line.append("  › ", style="bold bright_cyan")
            else:
                line.append(f"  {i + 1}  ", style="dim")
            line.append(
                label, style=f"bold {base}" if i == self._option_index else base
            )
            rows.append(line)
        rows.append(Text(""))
        hint = Text()
        hint.append("←→/Tab", style="cyan")
        hint.append(f" {say('choose')}  ", style="dim")
        hint.append("1-9", style="cyan")
        hint.append(f" {say('pick')}  ", style="dim")
        hint.append("Enter", style="cyan")
        hint.append(f" {say('do it')}  ", style="dim")
        hint.append("Esc", style="cyan")
        hint.append(f" {say('cancel')}", style="dim")
        rows.append(hint)
        return Panel(
            Group(*rows),
            title=Text(say("Confirm"), style="bold yellow"),
            border_style="yellow",
            padding=(0, 1),
            expand=True,
        )

    def _render_ask_text(self) -> RenderableType:
        payload = self._current.payload or {}
        prompt = said_prompt(payload)
        placeholder = payload.get("placeholder", "")
        rows: list[RenderableType] = []
        if prompt:
            rows.append(Text(prompt, style="bold"))
        if placeholder:
            rows.append(Text(placeholder, style="dim italic"))
        rows.append(Text(""))
        rows.append(
            Text(
                f"↓ {say('Type your answer in the input below')} ↓",
                style="dim cyan italic",
            )
        )
        rows.append(Text(""))
        hint = Text()
        hint.append("Enter", style="cyan")
        hint.append(f" {say('send')}  ", style="dim")
        hint.append("Esc", style="cyan")
        hint.append(f" {say('cancel')}", style="dim")
        rows.append(hint)
        return Panel(
            Group(*rows),
            title=Text(say("A question for you"), style="bold cyan"),
            border_style="cyan",
            padding=(0, 1),
            expand=True,
        )

    def _render_selection(self) -> RenderableType:
        payload = self._current.payload or {}
        prompt = said_prompt(payload)
        options = self._options()
        multi = bool(payload.get("multi", False))
        rows: list[RenderableType] = []
        if prompt:
            rows.append(Text(prompt, style="bold"))
        rows.append(Text(""))
        for i, opt in enumerate(options):
            opt_id = str(opt.get("id", ""))
            label = opt.get("label", opt_id)
            desc = opt.get("description", "")
            line = Text()
            if i == self._option_index:
                line.append(" › ", style="bold bright_cyan")
            else:
                line.append("   ", style="dim")
            if multi:
                checked = "[x]" if opt_id in self._multi_selected else "[ ]"
                line.append(f"{checked} ", style="cyan")
            line.append(
                label,
                style="bold bright_cyan" if i == self._option_index else "white",
            )
            if desc:
                line.append(f"  — {desc}", style="dim")
            rows.append(line)
        rows.append(Text(""))
        hint = Text()
        hint.append("↑↓", style="cyan")
        hint.append(f" {say('choose')}  ", style="dim")
        if multi:
            hint.append("Space", style="cyan")
            hint.append(f" {say('pick')}  ", style="dim")
        hint.append("Enter", style="cyan")
        hint.append(f" {say('send')}  ", style="dim")
        if self._own_words():
            hint.append(
                f"{say('or write your own answer below')}  ",
                style="dim",
            )
        hint.append("Esc", style="cyan")
        hint.append(f" {say('cancel')}", style="dim")
        rows.append(hint)
        title_text = say("Choose some" if multi else "Choose one")
        return Panel(
            Group(*rows),
            title=Text(title_text, style="bold cyan"),
            border_style="cyan",
            padding=(0, 1),
            expand=True,
        )

    def _render_card(self) -> RenderableType:
        """Render card content with replyable actions and link references."""
        payload = self._current.payload or {}
        title = payload.get("title", "")
        subtitle = payload.get("subtitle", "")
        icon = payload.get("icon", "")
        body = payload.get("body", "")
        fields = payload.get("fields") or []
        footer = payload.get("footer", "")
        accent = payload.get("accent", "neutral")

        accent_map = {
            "primary": "bright_cyan",
            "info": "blue",
            "success": "bright_green",
            "warning": "yellow",
            "danger": "bright_red",
            "neutral": "white",
        }
        border = accent_map.get(accent, "white")

        rows: list[RenderableType] = []
        header = f"{icon} {title}".strip() if icon else title
        if subtitle:
            header_line = Text()
            header_line.append(header, style="bold")
            header_line.append("  ")
            header_line.append(subtitle, style="dim")
            rows.append(header_line)
        elif header:
            rows.append(Text(header, style="bold"))

        if body:
            rows.append(Text(""))
            rows.append(Text(body))

        if fields:
            rows.append(Text(""))
            for f in fields:
                line = Text()
                line.append("  ", style="dim")
                line.append(f.get("label", ""), style="bold")
                line.append(": ")
                line.append(str(f.get("value", "")))
                rows.append(line)

        actions = self._options()
        if actions:
            rows.append(Text(""))
            for i, opt in enumerate(actions):
                label = opt.get("label", opt.get("id", "?"))
                style_map = {
                    "primary": "bright_cyan",
                    "secondary": "white",
                    "danger": "bright_red",
                }
                base = style_map.get(opt.get("style", "secondary"), "white")
                line = Text()
                if i == self._option_index:
                    line.append("  › ", style="bold bright_cyan")
                else:
                    line.append(f"  {i + 1}  ", style="dim")
                line.append(
                    label,
                    style=f"bold {base}" if i == self._option_index else base,
                )
                rows.append(line)

        # Link actions are informational because the overlay cannot open a browser.
        all_actions = payload.get("actions") or []
        link_actions = [a for a in all_actions if a.get("style") == "link"]
        if link_actions:
            rows.append(Text(""))
            for la in link_actions:
                line = Text()
                line.append("  🔗 ", style="dim")
                line.append(la.get("label", la.get("id", "?")), style="cyan")
                url = la.get("url")
                if url:
                    line.append(f"  {url}", style="dim underline")
                rows.append(line)

        if footer:
            rows.append(Text(""))
            rows.append(Text(footer, style="dim italic"))

        rows.append(Text(""))
        hint = Text()
        hint.append("←→/↑↓", style="cyan")
        hint.append(f" {say('choose')}  ", style="dim")
        hint.append("1-9", style="cyan")
        hint.append(f" {say('pick')}  ", style="dim")
        hint.append("Enter", style="cyan")
        hint.append(f" {say('send')}  ", style="dim")
        hint.append("Esc", style="cyan")
        hint.append(f" {say('cancel')}", style="dim")
        rows.append(hint)

        return Panel(
            Group(*rows),
            title=Text(title or say("Card"), style=f"bold {border}"),
            border_style=border,
            padding=(0, 1),
            expand=True,
        )
