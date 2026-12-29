"""The browser and the computer of a Gem, as its user set them."""

from typing import Any

from kohakuterrarium.studio.gems.record.settings import GemSettings

BROWSER, COMPUTER = "browser", "computer"


def give(agent: Any, settings: GemSettings | None) -> None:
    """Have the plugins of its creature follow the settings of the Gem from now on, or
    with None those of every creature again."""
    if (browser := agent.plugins.get_plugin(BROWSER)) is not None:
        browser.given = settings.browser if settings else None
    if (computer := agent.plugins.get_plugin(COMPUTER)) is not None:
        computer.given = settings.computer if settings else ""


def has_browser(agent: Any) -> bool:
    """Whether its creature has a browser that can start."""
    return bool(_running(agent, BROWSER) and _running(agent, BROWSER).open_here())


def has_computer(agent: Any) -> bool:
    """Whether its creature has a place with a screen to work at."""
    return bool(_running(agent, COMPUTER) and _running(agent, COMPUTER).places())


def _running(agent: Any, name: str) -> Any:
    plugins = getattr(agent, "plugins", None)
    if plugins is None or not plugins.is_enabled(name):
        return None
    return plugins.get_plugin(name)


__all__ = ["give", "has_browser", "has_computer"]
