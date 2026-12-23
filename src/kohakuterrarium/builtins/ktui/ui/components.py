"""Every kt.ui component's terminal form, assembled from the handlers of this package.

A component without one is drawn as its text (``kt_ui.fallback``), so nothing the model
writes is lost (D10).
"""

from kohakuterrarium.builtins.ktui.ui import (
    charts,
    content,
    controls,
    layout,
    links,
    quiz,
    table,
    timer,
)
from kohakuterrarium.builtins.ktui.ui.mount import HANDLERS, mount
from kohakuterrarium.builtins.ktui.ui.notation import draw as notation

for part in (charts, content, controls, layout, links, notation, quiz, table, timer):
    HANDLERS.update(part.HANDLERS)

__all__ = ["HANDLERS", "mount"]
