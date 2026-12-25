"""The part a creature's computer has in KohakuTerrarium's own browser."""

from typing import Any

from kohakuterrarium.computer.places.protocol import BrowserWindow, OpenBrowser
from kohakuterrarium.modules.plugin.base import PluginContext
from kohakuterrarium.utils.deferred import deferred

kept_browser = deferred("kohakuterrarium.browser.kept.browser:kept_browser")
playwright = deferred("kohakuterrarium.browser.driver.playwright:PlaywrightDriver")

# What the browser plugin says of the creature: with the logins that are kept, or
# with a browser that starts empty.
SHARED, APART = "shared", frozenset({"own", "limited", "apart"})


class OpensBrowser:
    """An ``OpenBrowser`` for the account of a creature."""

    def __init__(self, account_dir: str | None, fresh: bool) -> None:
        self._account_dir = account_dir
        self.fresh = fresh

    async def __call__(self, *where: Any, **around: Any) -> BrowserWindow:
        kept = kept_browser(self._account_dir, playwright())
        return await kept.open_window(*where, **around, fresh=self.fresh)


def browser_of(context: PluginContext) -> OpenBrowser | None:
    """What opens a window of the browser, as the user set it for the creature's
    browser tools; ``None`` where they have none."""
    agent = context.host_agent
    plugins = getattr(agent, "plugins", None)
    plugin = plugins.get_plugin("browser") if plugins is not None else None
    standing = plugin.standing() if plugin is not None else ""
    if standing != SHARED and standing not in APART:
        return None
    return OpensBrowser(getattr(agent, "account_dir", None), standing != SHARED)
