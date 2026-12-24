"""Which screens a creature has, for whoever shows them."""

from typing import Any

PLUGIN = "computer"


def screens_of(agent: Any) -> list[str]:
    """The places a creature works at with mouse and keyboard; none when that is off."""
    plugins = getattr(agent, "plugins", None)
    plugin = plugins.get_plugin(PLUGIN) if plugins is not None else None
    if plugin is None or not plugins.is_enabled(PLUGIN):
        return []
    return list(plugin.places())
