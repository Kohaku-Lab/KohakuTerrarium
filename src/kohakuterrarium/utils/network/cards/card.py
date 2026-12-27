"""One address of a network card, and the choice among several."""

import ipaddress
from collections.abc import Iterable
from dataclasses import dataclass

# Clash, sing-box and others give their own tunnel an address of this range; it is
# nobody's, on no network.
_MADE_UP = ipaddress.ip_network("198.18.0.0/15")


@dataclass(frozen=True)
class Card:
    """An IPv4 address of a card that is in use.

    ``has_gateway``: the network of the card has a way out of its own.
    ``is_hardware``: a device, or a bridge over one, and nothing a program made.
    ``metric``: of several ways out, the system takes the one with the lowest.
    """

    address: str
    is_tunnel: bool = False
    has_gateway: bool = False
    is_hardware: bool = False
    metric: int = 0

    @property
    def is_real(self) -> bool:
        """Whether other devices may be on its network."""
        address = ipaddress.ip_address(self.address)
        if self.is_tunnel or address.is_link_local or address in _MADE_UP:
            return False
        return self.has_gateway or self.is_hardware


def choose_address(outwards: str, cards: Iterable[Card]) -> str | None:
    """Where other devices of the network reach this computer.

    ``outwards`` is the address it goes to the internet with. It stands unless it is
    the one of a tunnel, and also when no card has a better one.
    """
    cards = list(cards)
    real = [card for card in cards if card.is_real]
    is_made_up = ipaddress.ip_address(outwards) in _MADE_UP
    is_known = any(card.address == outwards for card in cards)
    if any(card.address == outwards for card in real) or not (is_known or is_made_up):
        return outwards
    if real:
        return min(real, key=_order).address
    return None if is_made_up else outwards


def _order(card: Card) -> tuple[bool, bool, int]:
    return not card.has_gateway, not card.is_hardware, card.metric


__all__ = ["Card", "choose_address"]
