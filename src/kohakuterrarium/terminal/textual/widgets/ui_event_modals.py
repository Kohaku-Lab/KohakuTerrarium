"""Collect structured UI-event replies in a shared modal result contract.

Every modal returns an action ID plus optional values so the output router can
submit replies uniformly across confirmation, text, and selection events.
"""

from typing import Any

from rich.cells import cell_len
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.screen import ModalScreen
from textual.widgets import (
    Button,
    Checkbox,
    Input,
    Label,
    RadioButton,
    RadioSet,
    Static,
)

from kohakuterrarium.terminal.ktui.words import say

# The cells for the buttons of a confirmation; wider ones stand below each other.
_ROW_CELLS = 82
# A shared result shape lets all modal types use one router submission path.
ModalResult = dict[str, Any] | None


class BusConfirmModal(ModalScreen[ModalResult]):
    """Collect an action from a multi-button confirmation prompt."""

    DEFAULT_CSS = """
    BusConfirmModal {
        align: center middle;
    }
    #bus-confirm-container {
        width: 90%;
        height: auto;
        max-width: 90;
        max-height: 100%;
        border: thick $warning 60%;
        border-title-color: $warning;
        border-title-align: left;
        background: $surface;
        padding: 1 2;
    }
    BusConfirmModal #bus-confirm-scroll {
        height: auto;
        max-height: 60vh;
        margin-top: 1;
    }
    BusConfirmModal #bus-confirm-detail {
        color: $text-muted;
    }
    BusConfirmModal #bus-confirm-actions {
        height: auto;
        margin-top: 1;
        align: center middle;
    }
    BusConfirmModal Button {
        margin-left: 1;
        margin-right: 1;
    }
    """

    BINDINGS = [
        Binding("escape", "cancel", say("Cancel")),
        Binding("pageup", "scroll_detail(-1)", say("read all"), show=False),
        Binding("pagedown", "scroll_detail(1)", say("read all"), show=False),
    ]

    def __init__(self, prompt: str, detail: str, options: list[dict]):
        super().__init__()
        self._prompt = prompt
        self._detail = detail
        self._options = options or []

    def compose(self):
        children = [Label(self._prompt, id="bus-confirm-prompt", markup=False)]
        if self._detail:
            detail = Static(self._detail, id="bus-confirm-detail", markup=False)
            scroll = VerticalScroll(detail, id="bus-confirm-scroll")
            scroll.can_focus = False
            children.append(scroll)
        labels = [str(opt.get("label", opt.get("id", "?"))) for opt in self._options]
        # a button takes its label, a cell on each side, its border and its margins
        stacked = sum(max(16, cell_len(label) + 4) + 2 for label in labels) > _ROW_CELLS
        button_row = []
        for label, opt in zip(labels, self._options):
            variant_map = {
                "primary": "primary",
                "secondary": "default",
                "danger": "error",
            }
            variant = variant_map.get(opt.get("style", "secondary"), "default")
            btn = Button(
                label,
                id=f"act-{opt.get('id', '')}",
                variant=variant,
                compact=stacked,
            )
            button_row.append(btn)
        actions = Vertical if stacked else Horizontal
        children.append(actions(*button_row, id="bus-confirm-actions"))
        yield Vertical(*children, id="bus-confirm-container")

    def on_mount(self) -> None:
        try:
            self.query_one("#bus-confirm-container", Vertical).border_title = say(
                "Confirm"
            )
        except Exception:
            pass
        self.call_after_refresh(self._show_scroll_hint)

    def _show_scroll_hint(self) -> None:
        """Name the scroll keys on the border when the detail does not fit."""
        for scroll in self.query("#bus-confirm-scroll"):
            if scroll.max_scroll_y > 0:
                box = self.query_one("#bus-confirm-container", Vertical)
                box.border_subtitle = f"PgUp/PgDn: {say('read all')}"

    def action_scroll_detail(self, direction: int) -> None:
        for scroll in self.query("#bus-confirm-scroll"):
            if direction < 0:
                scroll.scroll_page_up(animate=False)
            else:
                scroll.scroll_page_down(animate=False)

    def on_button_pressed(self, event: Button.Pressed) -> None:
        btn_id = event.button.id or ""
        if btn_id.startswith("act-"):
            self.dismiss({"action_id": btn_id[len("act-") :]})

    def action_cancel(self) -> None:
        self.dismiss(None)


class BusAskTextModal(ModalScreen[ModalResult]):
    """Collect free-text input for a structured UI event."""

    DEFAULT_CSS = """
    BusAskTextModal {
        align: center middle;
    }
    #bus-asktext-container {
        width: 70;
        height: auto;
        max-width: 100;
        border: thick $primary 60%;
        border-title-color: $primary;
        border-title-align: left;
        background: $surface;
        padding: 1 2;
    }
    BusAskTextModal Input {
        margin-top: 1;
    }
    BusAskTextModal #bus-asktext-actions {
        height: auto;
        margin-top: 1;
        align: center middle;
    }
    BusAskTextModal Button {
        margin-left: 1;
        margin-right: 1;
    }
    """

    BINDINGS = [Binding("escape", "cancel", say("Cancel"))]

    def __init__(
        self,
        prompt: str,
        placeholder: str = "",
        default: str = "",
        multiline: bool = False,
    ):
        super().__init__()
        self._prompt = prompt
        self._placeholder = placeholder
        self._default = default
        # The payload contract is retained although this widget currently uses Input.
        self._multiline = multiline

    def compose(self):
        yield Vertical(
            Label(self._prompt, id="bus-asktext-prompt"),
            Input(
                value=self._default,
                placeholder=self._placeholder,
                id="bus-asktext-input",
            ),
            Horizontal(
                Button(say("Submit"), id="act-submit", variant="primary"),
                Button(say("Cancel"), id="act-cancel"),
                id="bus-asktext-actions",
            ),
            id="bus-asktext-container",
        )

    def on_mount(self) -> None:
        try:
            self.query_one("#bus-asktext-container", Vertical).border_title = say(
                "A question for you"
            )
            self.query_one("#bus-asktext-input", Input).focus()
        except Exception:
            pass

    def _submit(self) -> None:
        try:
            text = self.query_one("#bus-asktext-input", Input).value
        except Exception:
            text = ""
        self.dismiss({"action_id": "submit", "values": {"text": text}})

    def on_input_submitted(self, _event: Input.Submitted) -> None:
        self._submit()

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "act-submit":
            self._submit()
        else:
            self.action_cancel()

    def action_cancel(self) -> None:
        self.dismiss(None)


class BusSelectionModal(ModalScreen[ModalResult]):
    """Collect one or multiple selections for a structured UI event."""

    DEFAULT_CSS = """
    BusSelectionModal {
        align: center middle;
    }
    #bus-selection-container {
        width: 70;
        max-height: 30;
        max-width: 100;
        border: thick $primary 60%;
        border-title-color: $primary;
        border-title-align: left;
        background: $surface;
        padding: 1 2;
    }
    BusSelectionModal #bus-selection-options {
        max-height: 18;
        overflow-y: auto;
    }
    BusSelectionModal #bus-selection-actions {
        height: auto;
        margin-top: 1;
        align: center middle;
    }
    BusSelectionModal Button {
        margin-left: 1;
        margin-right: 1;
    }
    """

    BINDINGS = [Binding("escape", "cancel", say("Cancel"))]

    def __init__(
        self,
        prompt: str,
        options: list[dict],
        multi: bool = False,
        default: Any = None,
    ):
        super().__init__()
        self._prompt = prompt
        self._options = options or []
        self._multi = multi
        self._default = default

    def compose(self):
        prompt = Label(self._prompt, id="bus-selection-prompt")
        if self._multi:
            checkbox_widgets = []
            defaults = set(self._default) if isinstance(self._default, list) else set()
            for opt in self._options:
                opt_id = str(opt.get("id", ""))
                label = opt.get("label", opt_id)
                desc = opt.get("description")
                disp = f"{label} — {desc}" if desc else label
                checkbox_widgets.append(
                    Checkbox(disp, value=(opt_id in defaults), id=f"opt-{opt_id}")
                )
            options_widget = Vertical(*checkbox_widgets, id="bus-selection-options")
        else:
            radio_buttons = []
            for opt in self._options:
                opt_id = str(opt.get("id", ""))
                label = opt.get("label", opt_id)
                desc = opt.get("description")
                disp = f"{label} — {desc}" if desc else label
                value = opt_id == self._default
                radio_buttons.append(RadioButton(disp, value=value, id=f"opt-{opt_id}"))
            options_widget = RadioSet(*radio_buttons, id="bus-selection-options")
        yield Vertical(
            prompt,
            options_widget,
            Horizontal(
                Button(say("Submit"), id="act-submit", variant="primary"),
                Button(say("Cancel"), id="act-cancel"),
                id="bus-selection-actions",
            ),
            id="bus-selection-container",
        )

    def on_mount(self) -> None:
        try:
            self.query_one("#bus-selection-container", Vertical).border_title = say(
                "Choose some" if self._multi else "Choose one"
            )
        except Exception:
            pass

    def _selected_ids(self) -> Any:
        if self._multi:
            chosen: list[str] = []
            for opt in self._options:
                opt_id = str(opt.get("id", ""))
                try:
                    cb = self.query_one(f"#opt-{opt_id}", Checkbox)
                    if cb.value:
                        chosen.append(opt_id)
                except Exception:
                    continue
            return chosen
        try:
            radio_set = self.query_one("#bus-selection-options", RadioSet)
            pressed = radio_set.pressed_button
            if pressed is not None and pressed.id and pressed.id.startswith("opt-"):
                return pressed.id[len("opt-") :]
        except Exception:
            pass
        return ""

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "act-submit":
            self.dismiss(
                {"action_id": "submit", "values": {"selected": self._selected_ids()}}
            )
        else:
            self.action_cancel()

    def action_cancel(self) -> None:
        self.dismiss(None)
