"""Hands for a creature whose config names a place."""

from typing import Any
from uuid import uuid4

from kohakuterrarium.core.host_resources import engine_of
from kohakuterrarium.errors import ConfigError
from kohakuterrarium.hypha.errors import PlaceTextError
from kohakuterrarium.hypha.hands import Hands
from kohakuterrarium.hypha.pool import whose
from kohakuterrarium.hypha.saved import SavedPlaces, not_open, open_to_accounts
from kohakuterrarium.utils.limits import limits_of


def open_hands(agent: Any, text: str, *, closed_too: bool = False) -> Hands:
    """The hands of ``agent`` at the place ``text`` names; nothing is opened yet.

    Raises ``ConfigError`` for a text that names no place, and for a place that is not
    open to the account of the creature; ``closed_too`` gives hands that do nothing
    there until the administrator opens it.
    """
    try:
        place = SavedPlaces().find(text)
    except PlaceTextError as error:
        raise ConfigError(f"works_at: {error}") from error
    if getattr(type(agent), "is_external_creature", False):
        raise ConfigError(
            f"{agent.config.name} is run by another program, whose tools work on this "
            f"computer only. Use a model of KT's own to work at {place.label}"
        )
    is_limited = limits_of(agent) is not None
    is_closed = is_limited and not open_to_accounts(place)
    if is_closed and not closed_too:
        raise ConfigError(not_open(place))
    hands = Hands(
        place,
        f"{agent.config.name}-{uuid4().hex[:8]}",
        packages_too=agent.config.package_tools_here,
        account=whose(engine_of(agent), place),
        limited=is_limited,
        closed=is_closed,
    )
    hands.project.begin()
    return hands


__all__ = ["open_hands"]
