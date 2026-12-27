"""The addresses of this machine on its networks."""

import ipaddress
import socket

from kohakuterrarium.utils.network.cards.card import choose_address
from kohakuterrarium.utils.network.cards.listed import listed_cards


def lan_address() -> str | None:
    """Return the address other devices on this network reach this machine at.

    A VPN or a proxy that takes the way to the internet does not change it.
    """
    outwards = _outwards()
    return outwards and choose_address(outwards, listed_cards())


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
