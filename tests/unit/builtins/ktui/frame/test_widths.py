"""Unit tests for :mod:`kohakuterrarium.builtins.ktui.frame.widths`."""

import pytest
from kohakutui import App
from kohakutui.ui import Composer, Pane

from kohakuterrarium.builtins.ktui.frame.widths import (
    MIN_WIDTH,
    RAIL,
    SIDE,
    panel_columns,
    panels,
)


@pytest.mark.parametrize("folded", ["", RAIL, SIDE])
@pytest.mark.parametrize("total", [80, 99, 100, 120, 159, 160, 200])
def test_panel_columns_are_the_ones_kohakutui_lays_out(total, folded):
    shown = panels(total, {folded: {"collapsed": True}} if folded else {})
    app = App(backend="test", size=(total, 12), mode="fullscreen")
    app.start()
    try:
        for name, panel in shown.items():
            side = "left" if name == RAIL else "right"
            app.panels.add(Pane(side=side, min=MIN_WIDTH[name], **panel))
        app.bottom.add(Composer(boxed=True))
        app.sync()
        top = next(line for line in app.screen() if "╭" in line)
    finally:
        app.stop()
    chat = top.index("╮") - top.index("╭") + 1
    assert panel_columns(total, shown) == total - chat, (total, top)


@pytest.mark.parametrize(
    ("columns", "shown"),
    [
        (80, []),
        (99, []),
        (100, [RAIL]),
        (159, [RAIL]),
        (160, [RAIL, SIDE]),
        (200, [RAIL, SIDE]),
    ],
)
def test_which_columns_there_are(columns, shown):
    assert list(panels(columns, {})) == shown
    # what was saved in a wider terminal brings no column back
    saved = {n: {"width": 30, "collapsed": False} for n in (RAIL, SIDE)}
    kept = panels(columns, saved)
    assert list(kept) == shown
    assert all(p == {"width": 30, "collapsed": False} for p in kept.values())
