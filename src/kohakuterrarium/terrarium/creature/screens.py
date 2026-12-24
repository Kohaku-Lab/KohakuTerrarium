"""Which screens a creature has, for whoever shows them."""

import asyncio
from collections.abc import AsyncIterator, Iterable
from contextlib import asynccontextmanager
from contextvars import ContextVar
from typing import TYPE_CHECKING, Any

from kohakuterrarium.utils.file.look import one_look

if TYPE_CHECKING:
    from kohakuterrarium.screen.source import Source

COMPUTER = "computer"
BROWSER = "browser"

# What a block of ``screens_read`` has looked up, by the ``id`` of the agent.
_read: ContextVar[dict[int, list[str]] | None] = ContextVar(
    "screens_read", default=None
)


@asynccontextmanager
async def screens_read(creatures: Iterable[Any]) -> AsyncIterator[None]:
    """Inside the block :func:`screens_of` reads no settings for ``creatures``."""
    agents = [getattr(creature, "agent", None) for creature in creatures]
    found = await asyncio.to_thread(_look_together, agents)
    token = _read.set(found)
    try:
        yield
    finally:
        _read.reset(token)


def screens_of(agent: Any) -> list[str]:
    """The places a creature works at with mouse and keyboard, and its browser."""
    found = (_read.get() or {}).get(id(agent))
    return _look(agent) if found is None else list(found)


def _look_together(agents: list[Any]) -> dict[int, list[str]]:
    with one_look():
        return {id(agent): _look(agent) for agent in agents}


def _look(agent: Any) -> list[str]:
    computer, browser = _plugin(agent, COMPUTER), _plugin(agent, BROWSER)
    places = list(computer.places()) if computer is not None else []
    if browser is not None and browser.open_here():
        places.append(BROWSER)
    return places


async def screen_of(agent: Any, place: str) -> "Source | None":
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
