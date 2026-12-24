"""kt.ui ``timer``: a countdown or a stopwatch."""

import asyncio
import time
from typing import Any

from kohakutui.ui import Button, Columns, Text
from rich.cells import cell_len, set_cell_size

from kohakuterrarium.builtins.kt_ui.fallback_extra import clock
from kohakuterrarium.builtins.ktui.ui.slot import Slot
from kohakuterrarium.builtins.ktui.ui.values import flag, number, text
from kohakuterrarium.builtins.ktui.words import say

# timers under each other start their time at one column
LABEL = 12


def _timer(parent: Slot, node: dict, scope: dict) -> None:
    """Start / pause and reset, as the web's timer; it ticks once a second while running. Its
    time survives the block being drawn again."""
    ui = parent.ui
    countdown = node.get("mode", "countdown") != "stopwatch"
    total = float(number(node.get("seconds"), scope) or 0)
    label = text(node.get("label"), scope)
    if label:
        label = set_cell_size(label, max(LABEL, cell_len(label) + 2))
    key = ui.key(node, scope) if ui is not None else ""
    state: dict[str, Any] | None = ui.remembered(key, None) if ui is not None else None
    if state is None:
        state = {"before": 0.0, "since": None, "drawn": None, "timer": None}
        # while the block is written there is nothing to remember yet
        if ui is not None and ui.live:
            ui.remember(key, state)
            if flag(node.get("autostart", False), scope):
                state["since"] = time.monotonic()

    def elapsed() -> float:
        since = state["since"]
        running = time.monotonic() - since if since is not None else 0.0
        return state["before"] + running

    def shown() -> dict[str, Any]:
        """The text of now; a countdown that has run out stops."""
        spent = elapsed()
        runs = [{"text": label, "tone": "muted"}]
        if countdown and spent >= total:
            state["before"], state["since"] = total, None
            runs.append({"text": clock(0), "tone": "attention", "bold": True})
            runs.append({"text": say("  time is up"), "tone": "attention"})
        else:
            left = total - spent + 0.999 if countdown else spent
            runs.append({"text": clock(left), "bold": True})
        return {"spans": runs}

    def segments() -> dict[str, Any]:
        verb = say("pause" if state["since"] is not None else "start")
        over = countdown and elapsed() >= total
        first = [] if over else [{"label": f"[ {verb} ]", "value": "toggle"}]
        return {
            "segments": [*first, {"label": f"[ {say('reset')} ]", "value": "reset"}]
        }

    if ui is not None and ui.over:
        # it stops with the block, at the time it shows
        state["before"], state["since"] = elapsed(), None
    row = parent.add(Columns(gap=4, pack=True))
    face = row.add(Text(**shown()))
    if ui is None or not ui.live:
        return
    buttons = row.add(Button(**segments(), separator="  "))
    state["drawn"] = face.node

    def redraw() -> None:
        face.update(**shown())
        buttons.update(**segments())

    def tick() -> None:
        # a redraw of the block may have put another face in its place
        if state["drawn"] is face.node and state["since"] is not None:
            redraw()
            again()

    def again() -> None:
        if state["timer"] is not None:
            state["timer"].cancel()
        state["timer"] = asyncio.get_running_loop().call_later(1.0, tick)

    def pressed(what: str) -> None:
        if what == "reset":
            state["before"], state["since"] = 0.0, None
        elif state["since"] is None:
            state["since"] = time.monotonic()
            again()
        else:
            state["before"], state["since"] = elapsed(), None
        redraw()

    ui.on_select(buttons.node, pressed, "buttons")
    if state["since"] is not None:
        again()


HANDLERS = {"timer": _timer}

__all__ = ["HANDLERS"]
