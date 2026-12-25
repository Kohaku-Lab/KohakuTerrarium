"""Every kt.ui component's terminal form, assembled from the handlers of this package.

A component without one is drawn as its text (``kt_ui.fallback``), so nothing the model
writes is lost (D10).
"""

from kohakuterrarium.terminal.ktui.ui import charts
from kohakuterrarium.terminal.ktui.ui import content
from kohakuterrarium.terminal.ktui.ui import controls
from kohakuterrarium.terminal.ktui.ui import layout
from kohakuterrarium.terminal.ktui.ui import links
from kohakuterrarium.terminal.ktui.ui import quiz
from kohakuterrarium.terminal.ktui.ui import table
from kohakuterrarium.terminal.ktui.ui import timer
from kohakuterrarium.terminal.ktui.ui.mount import HANDLERS, mount
from kohakuterrarium.terminal.ktui.ui.notation import draw as notation

for part in (charts, content, controls, layout, links, notation, quiz, table, timer):
    HANDLERS.update(part.HANDLERS)

__all__ = ["HANDLERS", "mount"]
