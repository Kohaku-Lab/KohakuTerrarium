"""Unit tests for :mod:`kohakuterrarium.builtins.ktui.frame.chrome`."""

import pytest
from kohakutui import App
from kohakutui.ui import Composer, Pane

from kohakuterrarium.builtins.ktui.frame.chrome import MIN_WIDTH, panel_columns


@pytest.mark.parametrize("folded", ["", "rail", "side"])
@pytest.mark.parametrize("shown", [("rail",), ("rail", "side")])
def test_panel_columns_are_the_ones_kohakutui_lays_out(shown, folded):
    widths = {"rail": 22, "side": 34}
    panels = {
        name: {"width": widths[name], "collapsed": name == folded} for name in shown
    }
    for total in (48, 60, 80, 88, 90, 100, 120, 200):
        app = App(backend="test", size=(total, 12), mode="fullscreen")
        app.start()
        try:
            for name in shown:
                side = "left" if name == "rail" else "right"
                spec = Pane(side=side, min=MIN_WIDTH[name], **panels[name])
                app.panels.add(spec)
            app.bottom.add(Composer(boxed=True))
            app.sync()
            top = next(line for line in app.screen() if "╭" in line)
        finally:
            app.stop()
        chat = top.index("╮") - top.index("╭") + 1
        assert panel_columns(total, panels) == total - chat, (total, top)
