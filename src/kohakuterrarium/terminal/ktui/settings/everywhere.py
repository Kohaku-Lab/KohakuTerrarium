"""What the user had set for every screen of theirs, for instance by asking a Gem.

Such values stand in KT's own preferences with the time they were set
(:mod:`kohakuterrarium.studio.identity.ui_prefs`). ktui takes each once; what the user
chooses in ktui afterwards stays.
"""

import asyncio
from typing import TYPE_CHECKING, Any

from kohakutui import THEMES

from kohakuterrarium.packages.walk import packages_fingerprint
from kohakuterrarium.studio.identity.changed import settings_stamp
from kohakuterrarium.studio.identity.ui_prefs import (
    load_prefs,
    set_everywhere,
    ui_prefs_path,
)
from kohakuterrarium.terminal.ktui.frame.ground import AUTO
from kohakuterrarium.terminal.ktui.frame.look import paint
from kohakuterrarium.terminal.ktui.remote.errors import RemoteError
from kohakuterrarium.utils.file.look import stat_of

if TYPE_CHECKING:
    from kohakuterrarium.terminal.ktui.shell.shell import KtuiShell

LOOKS_EVERY = 3.0
_PATH = "/api/settings/ui-prefs"
_LIGHT = "-light"
_KEY = "kt.attention."


class Everywhere:
    """Looks now and then whether something is new; a task of its own runs it."""

    def __init__(self, shell: "KtuiShell") -> None:
        self.shell = shell
        self._seen: Any = None
        self._settings: tuple | None = None

    async def follow(self) -> None:
        while True:
            try:
                await self.look()
            except (OSError, RemoteError):
                # The server or the folder is away; the next look may do better.
                pass
            await asyncio.sleep(LOOKS_EVERY)

    async def look(self) -> None:
        """Take what is new, and read the Settings page again when a setting changed."""
        engine = self.shell.engine
        if getattr(engine, "keeps_running", False):
            self.take((await engine.session.get(_PATH) or {}).get("values") or {})
        else:
            stat = await asyncio.to_thread(stat_of, ui_prefs_path())
            seen = None if stat is None else (stat.st_mtime_ns, stat.st_size)
            if seen != self._seen:
                self._seen = seen
                self.take(await asyncio.to_thread(load_prefs))
        settings = await asyncio.to_thread(_settings)
        if self._settings not in (None, settings):
            await self.shell.kept.load()
            self.shell.chrome.pages.settings.reload()
        self._settings = settings

    def take(self, prefs: dict[str, Any]) -> None:
        """Take the values that were set since ktui last took them."""
        shell, stamps = self.shell, set_everywhere(prefs)
        config = shell.config
        new = {key for key, at in stamps.items() if at > config.taken.get(key, 0)}
        if not new:
            return
        config.taken = {**config.taken, **stamps}
        if "theme" in new:
            config.theme = like(prefs.get("theme"), config.theme)
            paint(shell.app, config.theme)
        if "kt-locale" in new:
            config.language = str(prefs.get("kt-locale"))
            config.normalized().speak()
            shell.reworded()
        self._take_attention({key for key in new if key.startswith(_KEY)}, prefs)
        config.save()
        shell.chrome.pages.settings.reload()
        shell.refresh()

    def _take_attention(self, new: set[str], prefs: dict[str, Any]) -> None:
        def on(name: str) -> bool:
            return bool(prefs.get(_KEY + name))

        def asked(*names: str) -> bool:
            return any(_KEY + name in new for name in names)

        attention, system = self.shell.config.attention, "systemNotifications"
        allowed = on(system) or not asked(system)
        if asked(system, "notifyWaiting"):
            attention["notify_waiting"] = allowed and on("notifyWaiting")
        if asked(system, "notifyCompletion"):
            attention["notify_done"] = allowed and on("notifyCompletion")
        if asked("attentionSound"):
            attention["bell"] = on("attentionSound")
        if asked("dynamicTitle"):
            attention["title"] = on("dynamicTitle")
            self.shell.attention.update(force=True)


def _settings() -> tuple:
    return settings_stamp(), packages_fingerprint()


def like(wanted: Any, theme: str) -> str:
    """The theme for light or dark that is nearest to ``theme``; ``auto`` stays."""
    if wanted not in ("dark", "light") or theme == AUTO:
        return theme
    is_light = theme.endswith(_LIGHT)
    if theme != "terminal" and is_light == (wanted == "light"):
        return theme
    family = theme.removesuffix(_LIGHT).removesuffix("-dark")
    other = f"{family}-{wanted}"
    return other if other in THEMES else f"kohaku-{wanted}"


__all__ = ["Everywhere", "like"]
