"""The addresses of this machine on its networks."""

import ipaddress
import os
import socket

from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.network.cards import posix, windows
from kohakuterrarium.utils.network.cards.card import Card, choose_address

logger = get_logger(__name__)


def lan_address() -> str | None:
    """Return the address other devices on this network reach this machine at.

    A VPN or a proxy that takes the way to the internet does not change it.
    """
    outwards = _outwards()
    return outwards and choose_address(outwards, _cards())


def _outwards() -> str | None:
    """The address this machine goes to the internet with."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        try:
            # Connecting a datagram socket picks the outgoing interface; nothing is sent.
            sock.connect(("192.0.2.1", 9))
            address = sock.getsockname()[0]
        except OSError:
            return None
    return None if address.startswith(("127.", "0.")) else address


def _cards() -> list[Card]:
    """The cards of this machine; none when its system does not list them."""
    try:
        return windows.cards() if os.name == "nt" else posix.cards()
    except (OSError, AttributeError, ValueError) as exc:
        logger.debug("The network cards are not listed", error=str(exc))
        return []


def is_own_address(address: str) -> bool:
    """Whether the IP address ``address`` is one of this machine now."""
    is_v4 = ipaddress.ip_address(address).version == 4
    family = socket.AF_INET if is_v4 else socket.AF_INET6
    try:
        with socket.socket(family, socket.SOCK_DGRAM) as probe:
            probe.bind((address, 0))
    except OSError:
        return False
    return True


__all__ = ["is_own_address", "lan_address"]
