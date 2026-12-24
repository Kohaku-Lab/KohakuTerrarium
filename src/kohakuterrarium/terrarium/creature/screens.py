"""Which screens a creature has, for whoever shows them."""

from typing import Any

from kohakuterrarium.screen.source import Source

COMPUTER = "computer"
BROWSER = "browser"


def screens_of(agent: Any) -> list[str]:
    """The places a creature works at with mouse and keyboard, and its browser."""
    computer, browser = _plugin(agent, COMPUTER), _plugin(agent, BROWSER)
    places = list(computer.places()) if computer is not None else []
    if browser is not None and browser.open_here():
        places.append(BROWSER)
    return places


async def screen_of(agent: Any, place: str) -> Source | None:
    """The screen of ``agent`` in ``place``, or its first; ``None`` when it has none."""
    places = screens_of(agent)
    if not places:
        return None
    if (place or places[0]) == BROWSER and BROWSER in places:
        return await _plugin(agent, BROWSER).for_the_user()
    return _plugin(agent, COMPUTER).session(place)


def _plugin(agent: Any, name: str) -> Any | None:
    """The plugin when it is on."""
    plugins = getattr(agent, "plugins", None)
    plugin = plugins.get_plugin(name) if plugins is not None else None
    return plugin if plugin is not None and plugins.is_enabled(name) else None
