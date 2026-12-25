"""Tells whether a provider that was just changed can be reached with its key."""

from typing import TYPE_CHECKING

from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.wording.language import system_language

if TYPE_CHECKING:
    from kohakuterrarium.terminal.ktui.shell.shell import KtuiShell

look = deferred("kohakuterrarium.studio.setup.connect.look:look")


async def tell_look(shell: "KtuiShell", name: str, model: str = "") -> None:
    """Say what is right or wrong with the provider ``name``, and with ``model``."""
    seen = await look(name, model, system_language())
    if seen is None:
        return
    told = ". ".join(filter(None, (seen["title"], seen["cause"])))
    shell.app.notify(told, "success" if seen["ok"] else "error", 10)


__all__ = ["tell_look"]
