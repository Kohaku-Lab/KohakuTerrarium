"""kt.ui ``timer``: a countdown or a stopwatch."""

import asyncio
import time
from typing import Any

from kohakutui.ui import Button, Columns, Text
from rich.cells import cell_len, set_cell_size

from kohakuterrarium.builtins.kt_ui.fallback_extra import clock
from kohakuterrarium.terminal.ktui.ui.mount import Box
from kohakuterrarium.terminal.ktui.ui.values import flag, number, text
from kohakuterrarium.terminal.ktui.words import say

# timers under each other start their time at one column
LABEL = 12


def _timer(parent: Box, node: dict, scope: dict) -> None:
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
        state = {"before": 0.0, "since": None, "timer": None}
        # while the block is written there is nothing to remember yet
        if ui is not None and ui.live:
            ui.remember(key, state)
            if flag(node.get("autostart", False), scope):
                state["since"] = time.monotonic()

    def elapsed() -> float:
        since = state["since"]
        running = time.monotonic() - since if since is not None else 0.0
        return state["before"] + running

    spent = elapsed()
    over = countdown and spent >= total
    if over:
        state["before"], state["since"] = total, None
        runs = [
            {"text": clock(0), "tone": "attention", "bold": True},
            {"text": say("  time is up"), "tone": "attention"},
        ]
    else:
        left = total - spent + 0.999 if countdown else spent
        runs = [{"text": clock(left), "bold": True}]
    if ui is not None and ui.over:
        # it stops with the block, at the time it shows
        state["before"], state["since"] = spent, None
    row = parent.add(Columns(gap=4, pack=True))
    row.add(Text(spans=[{"text": label, "tone": "muted"}, *runs]))
    if ui is None or not ui.live:
        return

    def pressed(what: str) -> None:
        if what == "reset":
            state["before"], state["since"] = 0.0, None
        elif state["since"] is None:
            state["since"] = time.monotonic()
        else:
            state["before"], state["since"] = elapsed(), None
        ui.remember(key, state, draw=True)

    verb = say("pause" if state["since"] is not None else "start")
    segments = [] if over else [{"label": f"[ {verb} ]", "value": "toggle"}]
    segments.append({"label": f"[ {say('reset')} ]", "value": "reset"})
    buttons = row.add(Button(segments=segments, separator="  "))
    ui.on_select(buttons.spec, key, pressed, "buttons")
    if state["timer"] is not None:
        state["timer"].cancel()
    if state["since"] is not None:
        again = asyncio.get_running_loop().call_later
        state["timer"] = again(1.0, lambda: ui.remember(key, state, draw=True))


HANDLERS = {"timer": _timer}

__all__ = ["HANDLERS"]
