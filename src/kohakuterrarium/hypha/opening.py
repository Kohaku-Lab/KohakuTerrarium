"""Hands for a creature whose config names a place."""

from typing import Any
from uuid import uuid4

from kohakuterrarium.core.host_resources import engine_of
from kohakuterrarium.errors import ConfigError
from kohakuterrarium.hypha.errors import PlaceTextError
from kohakuterrarium.hypha.hands import Hands
from kohakuterrarium.hypha.pool import whose
from kohakuterrarium.hypha.saved import SavedPlaces, open_to_accounts
from kohakuterrarium.utils.limits import limits_of


def open_hands(agent: Any, text: str) -> Hands:
    """The hands of ``agent`` at the place ``text`` names; nothing is opened yet.

    Raises ``ConfigError`` for a text that names no place, and for a place that is not
    open to the account of the creature.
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
    if limits_of(agent) is not None and not open_to_accounts(place):
        raise ConfigError(
            f"Your account may not work at {place.label}. The administrator can give it "
            "to accounts in the list of places"
        )
    hands = Hands(
        place,
        f"{agent.config.name}-{uuid4().hex[:8]}",
        packages_too=agent.config.package_tools_here,
        account=lambda: whose(engine_of(agent)),
    )
    hands.project.begin()
    return hands


__all__ = ["open_hands"]
