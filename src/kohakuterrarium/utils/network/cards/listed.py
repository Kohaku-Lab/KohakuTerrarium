"""The network cards, whatever the system."""

import os

from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.network.cards.card import Card

if os.name == "nt":
    from kohakuterrarium.utils.network.cards.windows import cards
else:
    from kohakuterrarium.utils.network.cards.posix import cards

logger = get_logger(__name__)


def listed_cards() -> list[Card]:
    """The cards of this computer that are in use; none when its system lists none."""
    try:
        return cards()
    except (OSError, AttributeError, ValueError) as exc:
        logger.debug("The network cards are not listed", error=str(exc))
        return []


__all__ = ["listed_cards"]
