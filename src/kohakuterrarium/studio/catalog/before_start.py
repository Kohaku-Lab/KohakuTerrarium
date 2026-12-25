"""What a user has to know of a creature or a recipe before a session of it starts."""

from collections.abc import Iterator
from pathlib import Path
from typing import Any

from kohakuterrarium.bootstrap.triggers import create_trigger
from kohakuterrarium.core.config.load import (
    AgentConfig,
    build_agent_config,
    load_agent_config,
)
from kohakuterrarium.packages.resolve import resolve_any_path
from kohakuterrarium.studio.catalog.packages.scan import creature_in, recipe_in
from kohakuterrarium.terrarium.config import is_recipe, load_terrarium_config

# The triggers whose times are known without running code of somebody else.
_BY_THE_CLOCK = ("timer", "schedule")


def before_start(path: str | Path) -> dict[str, Any]:
    """``{description, wakes_at}`` of the config at ``path`` (requires blocking).

    ``wakes_at`` is when one of its creatures would wake by itself first if it was
    started now, in seconds since 1970, or None.
    """
    found = resolve_any_path(path)
    folder = found.parent if found.is_file() else found
    if is_recipe(found):
        said = recipe_in(folder)
        creatures = load_terrarium_config(found).creatures
        configs = [
            build_agent_config(one.config_data, one.base_dir) for one in creatures
        ]
    else:
        said, configs = creature_in(folder), [load_agent_config(found)]
    times = [at for config in configs for at in _times(config)]
    return {
        "description": said["description"] or "",
        "wakes_at": min(times, default=None),
    }


def _times(config: AgentConfig) -> Iterator[float]:
    for entry in config.triggers:
        if entry.type not in _BY_THE_CLOCK:
            continue
        trigger = create_trigger(entry, None, None)
        if trigger is not None and (at := trigger.next_at()) is not None:
            yield at


__all__ = ["before_start"]
